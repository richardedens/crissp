"""ECDSA over P-256 with SHA-256 (FIPS 186-5, SEC 1), in the standard library only (E12-F2-07).

What a passkey signs with (COSE ES256), checked the way lib/signed.py checks Ed25519: pure Python, affine coordinates
(one check takes milliseconds), strict about what it reads. A public key is an uncompressed SEC 1 point on the curve;
a signature is strict DER (one short-form SEQUENCE of two minimal, positive INTEGERs and nothing after), with r and s
in [1, n-1]. Anything else verifies as False.

    verify(public, message, signature)   the signature is the key's over exactly this message
    point(public), der_signature(data)    the key's point and the signature's (r, s), or None when they are none
    public_key(secret), sign(secret, message, k)   the curve the other way: the tests' stand-in authenticator
"""

import hashlib

P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
A = P - 3
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551  # the order of the base point
G = (
    0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
    0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5,
)
Point = tuple[int, int] | None  # None is the point at infinity


def _tangent(a: tuple[int, int]) -> int:
    """The slope of the tangent at a: doubling a point."""
    return (3 * a[0] * a[0] + A) * pow(2 * a[1], -1, P) % P


def _add(a: Point, b: Point) -> Point:
    if a is None:
        return b
    if b is None:
        return a
    if a[0] == b[0] and (a[1] + b[1]) % P == 0:
        return None
    slope = _tangent(a) if a[0] == b[0] else (b[1] - a[1]) * pow(b[0] - a[0], -1, P) % P
    x = (slope * slope - a[0] - b[0]) % P
    return x, (slope * (a[0] - x) - a[1]) % P


def _times(n: int, point: Point) -> Point:
    out: Point = None
    while n:
        if n & 1:
            out = _add(out, point)
        point = _add(point, point)
        n >>= 1
    return out


def _on_curve(x: int, y: int) -> bool:
    return (y * y - (x * x * x + A * x + B)) % P == 0


def point(public: bytes) -> Point:
    """The point of an uncompressed SEC 1 key (0x04, x, y), or None when it is no point of the curve."""
    if len(public) != 65 or public[0] != 4:
        return None
    x, y = int.from_bytes(public[1:33], "big"), int.from_bytes(public[33:], "big")
    if x >= P or y >= P or not _on_curve(x, y):
        return None
    return x, y


def _der_integer(data: bytes, at: int) -> tuple[int, int] | None:
    """A minimal, positive DER INTEGER at this offset and the offset after it, or None."""
    if at + 2 > len(data) or data[at] != 2:
        return None
    size = data[at + 1]
    body = data[at + 2 : at + 2 + size]
    if size == 0 or len(body) != size or body[0] & 0x80:
        return None
    if size > 1 and body[0] == 0 and not body[1] & 0x80:
        return None
    return int.from_bytes(body, "big"), at + 2 + size


def der_signature(data: bytes) -> tuple[int, int] | None:
    """(r, s) of a strict DER ECDSA signature, or None (a BER form, a long length, bytes after it)."""
    if len(data) < 2 or data[0] != 0x30 or data[1] != len(data) - 2:
        return None
    r = _der_integer(data, 2)
    s = _der_integer(data, r[1]) if r else None
    if r is None or s is None or s[1] != len(data):
        return None
    return r[0], s[0]


def _digest(message: bytes) -> int:
    return int.from_bytes(hashlib.sha256(message).digest(), "big")


def verify(public: bytes, message: bytes, signature: bytes) -> bool:
    """FIPS 186-5 (6.4.2): the signature is the key's over exactly this message (SHA-256)."""
    q, rs = point(public), der_signature(signature)
    if q is None or rs is None:
        return False
    r, s = rs
    if not (0 < r < N and 0 < s < N):
        return False
    w = pow(s, -1, N)
    found = _add(_times(_digest(message) * w % N, G), _times(r * w % N, q))
    return found is not None and found[0] % N == r


def _base_times(n: int) -> tuple[int, int]:
    found = _times(n % N, G)
    if found is None:
        raise ValueError("a scalar of 0 modulo n: no key and no nonce")
    return found


def public_key(secret: int) -> bytes:
    x, y = _base_times(secret)
    return b"\x04" + x.to_bytes(32, "big") + y.to_bytes(32, "big")


def _der(n: int) -> bytes:
    body = n.to_bytes(n.bit_length() // 8 + 1, "big")
    return b"\x02" + bytes([len(body)]) + body


def sign(secret: int, message: bytes, k: int) -> bytes:
    """The DER signature with this nonce k (the caller's; the tests choose it, as RFC 6979's vectors do)."""
    r = _base_times(k)[0] % N
    s = pow(k, -1, N) * (_digest(message) + r * secret) % N
    body = _der(r) + _der(s)
    return b"\x30" + bytes([len(body)]) + body
