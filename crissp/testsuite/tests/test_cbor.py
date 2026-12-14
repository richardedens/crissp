"""The CBOR subset WebAuthn uses (lib/cbor.py, E12-F2-07): definite lengths, integers, byte and text strings, arrays,
maps, false, true and null, in their shortest form. Checked against RFC 8949's own examples (Appendix A); everything
else is refused with CborError, never read loosely."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import cbor

# RFC 8949, Appendix A: (value, its encoding in hex)
VECTORS = [
    (0, "00"),
    (1, "01"),
    (10, "0a"),
    (23, "17"),
    (24, "1818"),
    (25, "1819"),
    (100, "1864"),
    (1000, "1903e8"),
    (1000000, "1a000f4240"),
    (1000000000000, "1b000000e8d4a51000"),
    (18446744073709551615, "1bffffffffffffffff"),
    (-1, "20"),
    (-10, "29"),
    (-100, "3863"),
    (-1000, "3903e7"),
    (False, "f4"),
    (True, "f5"),
    (None, "f6"),
    (b"", "40"),
    (bytes.fromhex("01020304"), "4401020304"),
    ("", "60"),
    ("a", "6161"),
    ("IETF", "6449455446"),
    ("ü", "62c3bc"),
    ([], "80"),
    ([1, 2, 3], "83010203"),
    ([1, [2, 3], [4, 5]], "8301820203820405"),
    ({}, "a0"),
    ({1: 2, 3: 4}, "a201020304"),
    ({"a": 1, "b": [2, 3]}, "a26161016162820203"),
    (["a", {"b": "c"}], "826161a161626163"),
]


@pytest.mark.parametrize(("value", "encoded"), VECTORS)
def test_reads_rfc_8949s_examples(value, encoded):
    read = cbor.loads(bytes.fromhex(encoded))
    assert read == value
    assert type(read) is type(value)


@pytest.mark.parametrize(("value", "encoded"), VECTORS)
def test_writes_rfc_8949s_examples(value, encoded):
    assert cbor.dumps(value).hex() == encoded


def test_a_prefix_is_read_and_says_where_it_ends():
    """WebAuthn's credential public key sits inside the authenticator data, with extensions possibly after it."""
    data = bytes.fromhex("ff") + bytes.fromhex("a201020304") + b"rest"
    assert cbor.load_prefix(data, 1) == ({1: 2, 3: 4}, 6)


def test_a_long_string_and_a_long_list_are_read():
    text = "x" * 300
    assert cbor.loads(cbor.dumps(text)) == text
    assert cbor.loads(cbor.dumps(list(range(30)))) == list(range(30))


REFUSED = [
    ("", "empty"),
    ("1a0000", "a truncated integer"),
    ("43010203ff", "bytes left over"),
    ("4401", "a truncated byte string"),
    ("1817", "23 in two bytes: not the shortest form"),
    ("190017", "23 in three bytes"),
    ("1a000000ff", "255 in five bytes"),
    ("1b00000000000000ff", "255 in nine bytes"),
    ("1c", "a reserved additional value"),
    ("5f4101ff", "an indefinite byte string"),
    ("9f01ff", "an indefinite array"),
    ("bf6161 01ff", "an indefinite map"),
    ("c074323031332d30332d32315432303a30343a30305a", "a tag"),
    ("f97c00", "a float"),
    ("f7", "undefined"),
    ("f0", "a simple value"),
    ("61ff", "text that is not UTF-8"),
    ("a201020103", "a key twice"),
    ("a18001", "an array as a key"),
    ("81" * 17 + "00", "nested too deep"),
]


@pytest.mark.parametrize(("encoded", "why"), REFUSED)
def test_anything_outside_the_subset_is_refused(encoded, why):
    with pytest.raises(cbor.CborError):
        cbor.loads(bytes.fromhex(encoded.replace(" ", "")))


def test_a_prefix_past_the_end_is_refused():
    with pytest.raises(cbor.CborError):
        cbor.load_prefix(b"\x01", 1)


@pytest.mark.parametrize("value", [1.5, object(), {(1,): 2}])
def test_writing_refuses_what_the_subset_has_not(value):
    with pytest.raises(cbor.CborError):
        cbor.dumps(value)


def test_writing_refuses_an_integer_beyond_64_bits():
    with pytest.raises(cbor.CborError):
        cbor.dumps(2**64)
