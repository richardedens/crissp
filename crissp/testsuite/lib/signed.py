"""Signed answers from another platform (F-203): Ed25519, in the standard library only.

The one Ed25519 of crissp. A platform the project trusts (one that runs agents without a session log or a terminal of
the product owner's, such as DevOS) signs what a person decided there with its Ed25519 key, the same way for both: a
new project's starting gates (crissp init --baseline) and the product owner's yes to crissp approve (--via <platform>
--answer, lib/approvers.py). crissp checks the signature with the public key the project trusts
(crissp/testsuite/approvers.json), never with a key the signed text brings along. The token:

    token = base64url(payload) "." base64url(Ed25519 signature over payload), both without padding
    payload = canonical JSON: keys sorted, no whitespace, UTF-8 as is

    verify(public, message, signature)  RFC 8032's Ed25519 check (pure Python: one check takes milliseconds)
    sign(seed, message), public_key(seed)   the same curve the other way: the tests' stand-in for a platform
    parts(token), payload_of(data)      the token's bytes and signature (strict base64url); its canonical JSON object
    read(token, public)                 the payload as a dict when the signature is the key's, else None
    make(payload, seed)                 a token (the tests', and a platform's that has no Ed25519 library of its own)
"""

import base64
import binascii
import hashlib
import json

P = 2**255 - 19
L = 2**252 + 27742317777372353535851937790883648493  # the order of the base point
D = -121665 * pow(121666, -1, P) % P
SQRT_M1 = pow(2, (P - 1) // 4, P)
Point = tuple[int, int, int, int]  # extended coordinates (X, Y, Z, T), x = X/Z, y = Y/Z, x*y = T/Z
ZERO: Point = (0, 1, 1, 0)


def _x(y: int, sign: int) -> int | None:
    """The x of the curve's point with this y and this low bit of x, or None when there is none."""
    if y >= P:
        return None
    x2 = (y * y - 1) * pow(D * y * y + 1, -1, P) % P
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (P + 3) // 8, P)
    if (x * x - x2) % P:
        x = x * SQRT_M1 % P
    if (x * x - x2) % P:
        return None
    return P - x if (x & 1) != sign else x


_GY = 4 * pow(5, -1, P) % P
_GX = _x(_GY, 0) or 0
G: Point = (_GX, _GY, 1, _GX * _GY % P)


def _add(a: Point, b: Point) -> Point:
    pa = (a[1] - a[0]) * (b[1] - b[0]) % P
    pb = (a[1] + a[0]) * (b[1] + b[0]) % P
    pc = 2 * a[3] * b[3] * D % P
    pd = 2 * a[2] * b[2] % P
    e, f, g, h = pb - pa, pd - pc, pd + pc, pb + pa
    return e * f % P, g * h % P, f * g % P, e * h % P


def _times(n: int, point: Point) -> Point:
    out = ZERO
    while n:
        if n & 1:
            out = _add(out, point)
        point = _add(point, point)
        n >>= 1
    return out


def _same(a: Point, b: Point) -> bool:
    return (a[0] * b[2] - b[0] * a[2]) % P == 0 and (a[1] * b[2] - b[1] * a[2]) % P == 0


def _encode(point: Point) -> bytes:
    z = pow(point[2], -1, P)
    x, y = point[0] * z % P, point[1] * z % P
    return (y | ((x & 1) << 255)).to_bytes(32, "little")


def _decode(data: bytes) -> Point | None:
    if len(data) != 32:
        return None
    y = int.from_bytes(data, "little")
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _x(y, sign)
    return None if x is None else (x, y, 1, x * y % P)


def _h(*parts: bytes) -> int:
    return int.from_bytes(hashlib.sha512(b"".join(parts)).digest(), "little")


def _secret(seed: bytes) -> tuple[int, bytes]:
    digest = hashlib.sha512(seed).digest()
    a = int.from_bytes(digest[:32], "little")
    return (a & ((1 << 254) - 8)) | (1 << 254), digest[32:]


def public_key(seed: bytes) -> bytes:
    return _encode(_times(_secret(seed)[0], G))


def sign(seed: bytes, message: bytes) -> bytes:
    a, prefix = _secret(seed)
    public = _encode(_times(a, G))
    r = _h(prefix, message) % L
    big_r = _encode(_times(r, G))
    return big_r + ((r + _h(big_r, public, message) % L * a) % L).to_bytes(32, "little")


def verify(public: bytes, message: bytes, signature: bytes) -> bool:
    """RFC 8032 (5.1.7): the signature is the key's over exactly this message."""
    if len(signature) != 64:
        return False
    a, r = _decode(public), _decode(signature[:32])
    s = int.from_bytes(signature[32:], "little")
    if a is None or r is None or s >= L:
        return False
    return _same(_times(s, G), _add(r, _times(_h(signature[:32], public, message) % L, a)))


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64url(text: str) -> bytes:
    """base64url, strictly: only its own alphabet (a "+" or "/" is standard base64, no token), padding optional."""
    text = text.rstrip("=")
    if "+" in text or "/" in text:
        raise binascii.Error("not base64url")
    return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)


def canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def parts(token: str) -> tuple[bytes, bytes] | None:
    """The token's payload bytes and signature, or None when it is no token (two base64url parts and one dot)."""
    head, dot, tail = token.strip().partition(".")
    if not dot:
        return None
    try:
        return _unb64url(head), _unb64url(tail)
    except binascii.Error:
        return None


def payload_of(data: bytes) -> dict | None:
    """The payload when the bytes are canonical JSON of an object (exactly what was signed), else None."""
    try:
        payload = json.loads(data)
    except ValueError:
        return None
    return payload if isinstance(payload, dict) and canonical(payload) == data else None


def make(payload: dict, seed: bytes) -> str:
    data = canonical(payload)
    return f"{_b64url(data)}.{_b64url(sign(seed, data))}"


def key_bytes(public: str) -> bytes | None:
    """A public key as approvers.json names it: the raw 32 bytes, standard base64."""
    try:
        raw = base64.b64decode(public.strip(), validate=True)
    except (binascii.Error, ValueError):
        return None
    return raw if len(raw) == 32 else None


def read(token: str, public: str) -> dict | None:
    """The token's payload when the key signed exactly it (and it is canonical JSON of an object), else None."""
    key, split = key_bytes(public), parts(token)
    if key is None or split is None or not verify(key, *split):
        return None
    return payload_of(split[0])
