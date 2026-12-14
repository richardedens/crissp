"""ECDSA over P-256 with SHA-256 (lib/p256.py, E12-F2-07): what a passkey signs with (COSE ES256), verified in the
standard library. Checked against RFC 6979's own key and signatures (A.2.5) and against Wycheproof's vectors, valid
and invalid (tests/fixtures/wycheproof-ecdsa-p256-sha256.json: the first five of each kind)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import p256

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "wycheproof-ecdsa-p256-sha256.json"

# RFC 6979, A.2.5: the P-256 key, and the SHA-256 signatures of "sample" and "test" with their k
SECRET = 0xC9AFA9D845BA75166B5C215767B1D6934E50C3DB36E89B127B8A622B120F6721
UX = 0x60FED4BA255A9D31C961EB74C6356D68C049B8923B61FA6CE669622E60F29FB6
UY = 0x7903FE1008B8BC99A41AE9E95628BC64F2F1B20C2D7E9F5177A3C294D4462299
PUBLIC = b"\x04" + UX.to_bytes(32, "big") + UY.to_bytes(32, "big")
RFC = [
    (
        b"sample",
        0xA6E3C57DD01ABE90086538398355DD4C3B17AA873382B0F24D6129493D8AAD60,
        0xEFD48B2AACB6A8FD1140DD9CD45E81D69D2C877B56AAF991C34D0EA84EAF3716,
        0xF7CB1C942D657C41D436C7A1B6E29F65F3E900DBB9AFF4064DC4AB2F843ACDA8,
    ),
    (
        b"test",
        0xD16B6AE827F17175E040871A1C7EC3500192C4C92677336EC2537ACAEE0008E0,
        0xF1ABB023518351CD71D881567B1EA663ED3EFCF6C5132B354F28D3B0B7D38367,
        0x019F4113742A2B14BD25926B49C649155F267E60D3814B4C0CC84250E46F0083,
    ),
]


def der(r: int, s: int) -> bytes:
    def integer(n: int) -> bytes:
        body = n.to_bytes((n.bit_length() + 8) // 8, "big")
        return b"\x02" + bytes([len(body)]) + body

    body = integer(r) + integer(s)
    return b"\x30" + bytes([len(body)]) + body


def test_the_public_key_is_rfc_6979s():
    assert p256.public_key(SECRET) == PUBLIC


@pytest.mark.parametrize(("message", "k", "r", "s"), RFC)
def test_signs_as_rfc_6979_with_its_k(message, k, r, s):
    assert p256.sign(SECRET, message, k) == der(r, s)


@pytest.mark.parametrize(("message", "k", "r", "s"), RFC)
def test_verifies_rfc_6979s_signatures(message, k, r, s):
    assert p256.verify(PUBLIC, message, der(r, s))
    assert not p256.verify(PUBLIC, message + b".", der(r, s))
    assert not p256.verify(PUBLIC, message, der(r, s + 1))


def vectors() -> list[dict]:
    return json.loads(FIXTURE.read_text())["vectors"]


def test_the_fixture_holds_valid_and_invalid_vectors():
    found = vectors()
    assert any(v["valid"] for v in found)
    assert any(not v["valid"] for v in found)
    assert {"BerEncodedSignature", "EdgeCasePublicKey", "ArithmeticError", "RangeCheck"} <= {
        flag for v in found for flag in v["flags"]
    }


@pytest.mark.parametrize("vector", vectors(), ids=lambda v: f"tc{v['id']}")
def test_wycheproof(vector):
    found = p256.verify(bytes.fromhex(vector["key"]), bytes.fromhex(vector["msg"]), bytes.fromhex(vector["sig"]))
    assert found is vector["valid"]


@pytest.mark.parametrize(
    ("public", "why"),
    [
        (PUBLIC[:-1], "too short"),
        (b"\x02" + PUBLIC[1:], "not uncompressed"),
        (b"\x04" + (UX + 1).to_bytes(32, "big") + UY.to_bytes(32, "big"), "not on the curve"),
        (b"\x04" + p256.P.to_bytes(32, "big") + UY.to_bytes(32, "big"), "a coordinate past the field"),
        (b"\x04" + bytes(64), "the point at infinity's stand-in"),
    ],
)
def test_a_public_key_that_is_no_point_is_refused(public, why):
    assert p256.point(public) is None
    assert not p256.verify(public, b"sample", der(*RFC[0][2:]))


@pytest.mark.parametrize(
    ("signature", "why"),
    [
        (b"", "empty"),
        (b"\x31\x06\x02\x01\x01\x02\x01\x01", "no sequence"),
        (b"\x30\x07\x02\x01\x01\x02\x01\x01", "the sequence's length off"),
        (b"\x30\x06\x02\x01\x01\x03\x01\x01", "no integer"),
        (b"\x30\x06\x02\x01\x01\x02\x02\x01", "an integer past the end"),
        (b"\x30\x07\x02\x02\x00\x01\x02\x01\x01", "a needless leading zero"),
        (b"\x30\x06\x02\x01\x81\x02\x01\x01", "a negative integer"),
        (b"\x30\x05\x02\x00\x02\x01\x01", "an empty integer"),
        (b"\x30\x81\x06\x02\x01\x01\x02\x01\x01", "a long length form for a short length"),
        (b"\x30\x08\x02\x01\x01\x02\x01\x01\x00\x00", "bytes after s"),
        (b"\x30\x06\x02\x01\x01\x02\x01\x01\x00", "bytes after the sequence"),
        (b"\x30\x84\x00\x00\x00\x06\x02\x01\x01\x02\x01\x01", "a length in more than one byte"),
    ],
)
def test_a_signature_that_is_no_strict_der_is_refused(signature, why):
    assert p256.der_signature(signature) is None


def test_der_reads_r_and_s():
    assert p256.der_signature(der(1, 2**255)) == (1, 2**255)


def test_r_or_s_out_of_range_is_refused():
    assert not p256.verify(PUBLIC, b"sample", der(0, 1))
    assert not p256.verify(PUBLIC, b"sample", der(1, p256.N))


def test_n_times_the_base_point_is_the_point_at_infinity():
    assert p256._times(p256.N, p256.G) is None


@pytest.mark.parametrize("secret", [0, p256.N])
def test_a_scalar_of_zero_is_no_key(secret):
    with pytest.raises(ValueError, match="no key"):
        p256.public_key(secret)


def test_the_point_at_infinity_adds_nothing():
    assert p256._add(p256.G, None) == p256._add(None, p256.G) == p256.G
