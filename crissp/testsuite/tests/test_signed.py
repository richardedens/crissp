"""Signed answers from another platform (lib/signed.py, F-203): Ed25519 in the standard library, checked against
RFC 8032's own test vectors, and the platforms' token (base64url payload "." base64url signature)."""

import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import signed

# RFC 8032, 7.1: TEST 1 (an empty message) and TEST 2 (one byte)
VECTORS = [
    (
        "9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60",
        "d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a",
        "",
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b",
    ),
    (
        "4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb",
        "3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c",
        "72",
        "92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da085ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00",
    ),
    (  # TEST 3 (two bytes)
        "c5aa8df43f9f837bedb7442f31dcb7b166d38535076f094b85ce3a2e0b4458f7",
        "fc51cd8e6218a1a38da47ed00230f0580816ed13ba3303ac5deb911548908025",
        "af82",
        "6291d657deec24024827e69c3abe01a30ce548a284743a445e3680d7db5ac3ac18ff9b538d16f290ae67f760984dc6594a7c15e9716ed28dc027beceea1ec40a",
    ),
    (  # TEST SHA(abc): the message is SHA-512 of "abc"
        "833fe62409237b9d62ec77587520911e9a759cec1d19755b7da901b96dca3d42",
        "ec172b93ad5e563bf4932c70e1245034c35467ef2efd4d64ebf819683467e2bf",
        "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f",
        "dc2a4459e7369633a52b1bf277839a00201009a3efbf3ecb69bea2186c26b58909351fc9ac90b3ecfdfbc7c66431e0303dca179c138ac17ad9bef1177331a704",
    ),
]
SEED = bytes(range(32))
KEY = base64.b64encode(signed.public_key(SEED)).decode()


@pytest.mark.parametrize("seed, public, message, signature", VECTORS)
def test_the_rfc_8032_vectors_sign_and_verify(seed, public, message, signature):
    seed, public, message, signature = (bytes.fromhex(x) for x in (seed, public, message, signature))
    assert signed.public_key(seed) == public
    assert signed.sign(seed, message) == signature
    assert signed.verify(public, message, signature)
    assert not signed.verify(public, message + b"x", signature)
    assert not signed.verify(public, message, signature[:63] + bytes([signature[63] ^ 1]))
    assert not signed.verify(public, message, signature[:-1])


def test_what_is_no_point_or_no_signature_is_refused():
    one = (1).to_bytes(32, "little")  # y = 1: x = 0, so the high bit (x odd) names no point
    assert signed._decode(one) == (0, 1, 1, 0)
    assert signed._decode(bytes(one[:31]) + b"\x80") is None
    assert signed._decode((signed.P).to_bytes(32, "little")) is None  # y out of the field
    assert signed._decode((2).to_bytes(32, "little")) is None  # y = 2 has no x on the curve
    assert signed._decode(b"short") is None
    public, message, signature = (bytes.fromhex(x) for x in VECTORS[0][1:])
    assert not signed.verify(signed._encode(signed.G)[:31] + b"\xff", message, signature)  # no key
    assert not signed.verify(public, message, (2).to_bytes(32, "little") + signature[32:])  # R no point
    assert not signed.verify(public, message, signature[:32] + signed.L.to_bytes(32, "little"))  # s too large
    malleated = (signed.L + int.from_bytes(signature[32:], "little")).to_bytes(32, "little")
    assert not signed.verify(public, message, signature[:32] + malleated)  # S + L: the same point, refused
    assert signed._same(signed._times(signed.L, signed.G), signed.ZERO)  # the base point has order L


def test_a_token_is_strict_base64url_with_one_dot():
    data, signature = b'{"a":1}', bytes(64)
    token = f"{signed._b64url(data)}.{signed._b64url(signature)}"
    assert signed.parts(token) == (data, signature)
    assert signed.parts(token.replace(".", "==.", 1)) == (data, signature)  # padding is optional, never needed
    for bad in ("", "no-dot", "a+b.c", "abc.d/e", "a$.b", "abcde.f", f"{token}.more"):
        assert signed.parts(bad) is None, bad
    assert signed.payload_of(data) == {"a": 1}
    for bad in (b'{"a": 1}', b"[1]", b"not json", b"\xff"):
        assert signed.payload_of(bad) is None, bad


def test_a_token_is_read_only_with_the_key_that_signed_exactly_it():
    payload = {"baseline": "shop", "by": "Ann <ann@example.org>", "files": {"pyproject.toml": "ab"}, "via": "DevOS"}
    token = signed.make(payload, SEED)
    head, tail = token.split(".")
    assert "=" not in token and json.loads(base64.urlsafe_b64decode(head + "=" * (-len(head) % 4))) == payload
    assert signed.read(token, KEY) == payload
    other = base64.b64encode(signed.public_key(bytes(32))).decode()
    assert signed.read(token, other) is None  # another key
    changed = signed._b64url(signed.canonical(payload | {"by": "Mallory"}))
    assert signed.read(f"{changed}.{tail}", KEY) is None  # the payload changed after signing
    loose = signed._b64url(json.dumps(payload).encode())  # not canonical: the bytes signed are not the ones read
    assert signed.read(f"{loose}.{signed._b64url(signed.sign(SEED, json.dumps(payload).encode()))}", KEY) is None
    listed = signed.canonical(["not", "an", "object"])
    assert signed.read(f"{signed._b64url(listed)}.{signed._b64url(signed.sign(SEED, listed))}", KEY) is None
    for bad in (head, f"{head}.!!", f"{signed._b64url(b'not json')}.{tail}", ""):
        assert signed.read(bad, KEY) is None
    for key in ("", "not base64!", base64.b64encode(b"short").decode()):
        assert signed.key_bytes(key) is None and signed.read(token, key) is None
