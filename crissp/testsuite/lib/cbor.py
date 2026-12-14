"""The CBOR subset WebAuthn uses (RFC 8949, E12-F2-07), in the standard library only.

A passkey's attestation object and its credential public key (COSE) are CBOR. crissp reads exactly the part WebAuthn
needs and refuses the rest with CborError, never reading it loosely: definite lengths in their shortest form,
unsigned and negative integers up to 64 bits, byte and text (UTF-8) strings, arrays, maps (keys: integers, text or
bytes, each once), false, true and null. No tags, floats, undefined, other simple values or indefinite lengths, and
at most 16 levels deep.

    loads(data)               the one value the bytes hold (nothing left over)
    load_prefix(data, at)     the value that starts at this offset and the offset where it ends
    dumps(value)              the value in its shortest encoding (the tests' stand-in authenticator writes with it)
"""

MAX_DEPTH = 16
_SIZES = {24: 1, 25: 2, 26: 4, 27: 8}  # additional information → the bytes of the argument that follow
_SHORTEST = {24: 24, 25: 1 << 8, 26: 1 << 16, 27: 1 << 32}  # the least argument each size may hold
_SIMPLE = {20: False, 21: True, 22: None}


class CborError(ValueError):
    """The bytes are no CBOR of the subset, or the value cannot be written in it."""


def _head(data: bytes, at: int) -> tuple[int, int, int]:
    """The major type, the argument and the offset after them, for the item that starts at this offset."""
    if at >= len(data):
        raise CborError("truncated: an item was expected")
    major, info = data[at] >> 5, data[at] & 31
    if info < 24:
        return major, info, at + 1
    if info not in _SIZES:
        raise CborError("an indefinite length or a reserved value")
    end = at + 1 + _SIZES[info]
    if end > len(data):
        raise CborError("truncated: the argument is cut off")
    argument = int.from_bytes(data[at + 1 : end], "big")
    if argument < _SHORTEST[info]:
        raise CborError("an argument not in its shortest form")
    return major, argument, end


def _string(data: bytes, at: int, size: int) -> tuple[bytes, int]:
    end = at + size
    if end > len(data):
        raise CborError("truncated: a string is cut off")
    return data[at:end], end


def _text(data: bytes, at: int, size: int) -> tuple[str, int]:
    raw, end = _string(data, at, size)
    try:
        return raw.decode("utf-8"), end
    except UnicodeDecodeError as error:
        raise CborError("text that is not UTF-8") from error


def _array(data: bytes, at: int, size: int, depth: int) -> tuple[list, int]:
    items = []
    for _ in range(size):
        item, at = _read(data, at, depth + 1)
        items.append(item)
    return items, at


def _map(data: bytes, at: int, size: int, depth: int) -> tuple[dict, int]:
    found: dict = {}
    for _ in range(size):
        key, at = _read(data, at, depth + 1)
        if isinstance(key, bool) or not isinstance(key, int | str | bytes):
            raise CborError("a map key that is no integer, text or bytes")
        if key in found:
            raise CborError("a map key twice")
        found[key], at = _read(data, at, depth + 1)
    return found, at


def _simple(argument: int) -> bool | None:
    if argument not in _SIMPLE:
        raise CborError("a float, undefined or another simple value")
    return _SIMPLE[argument]


def _read(data: bytes, at: int, depth: int) -> tuple[object, int]:
    if depth > MAX_DEPTH:
        raise CborError("nested too deep")
    major, argument, at = _head(data, at)
    readers = {
        0: lambda: (argument, at),
        1: lambda: (-1 - argument, at),
        2: lambda: _string(data, at, argument),
        3: lambda: _text(data, at, argument),
        4: lambda: _array(data, at, argument, depth),
        5: lambda: _map(data, at, argument, depth),
        7: lambda: (_simple(argument), at),
    }
    if major not in readers:
        raise CborError("a tag")
    return readers[major]()


def load_prefix(data: bytes, at: int = 0) -> tuple[object, int]:
    """The value that starts at this offset, and the offset where it ends (what follows is the caller's)."""
    return _read(data, at, 1)


def loads(data: bytes) -> object:
    """The one value these bytes hold; bytes left over are refused."""
    value, end = load_prefix(data)
    if end != len(data):
        raise CborError("bytes left over after the value")
    return value


def _encode_head(major: int, argument: int) -> bytes:
    if argument < 24:
        return bytes([major << 5 | argument])
    for info, size in _SIZES.items():
        if argument < 1 << (8 * size):
            return bytes([major << 5 | info]) + argument.to_bytes(size, "big")
    raise CborError("an integer beyond 64 bits")


def _write_simple(value: bool | None) -> bytes:
    return b"\xf6" if value is None else (b"\xf5" if value else b"\xf4")


def _write_int(value: int) -> bytes:
    return _encode_head(1, -1 - value) if value < 0 else _encode_head(0, value)


def _write_bytes(value: bytes) -> bytes:
    return _encode_head(2, len(value)) + value


def _write_text(value: str) -> bytes:
    raw = value.encode("utf-8")
    return _encode_head(3, len(raw)) + raw


def _write_list(value: list) -> bytes:
    return _encode_head(4, len(value)) + b"".join(dumps(item) for item in value)


def _write_dict(value: dict) -> bytes:
    return _encode_head(5, len(value)) + b"".join(dumps(k) + dumps(v) for k, v in value.items())


_WRITERS = ((int, _write_int), (bytes, _write_bytes), (str, _write_text), (list, _write_list), (dict, _write_dict))


def dumps(value: object) -> bytes:
    """The value in its shortest CBOR encoding (maps in their own order)."""
    if value is None or isinstance(value, bool):
        return _write_simple(value)
    for kind, writer in _WRITERS:
        if isinstance(value, kind):
            return writer(value)
    raise CborError(f"no CBOR of the subset for a {type(value).__name__}")
