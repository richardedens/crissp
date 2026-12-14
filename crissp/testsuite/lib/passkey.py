"""A passkey's registration and assertion, verified in the standard library (WebAuthn Level 3, E12-F2-07, D-10).

An agent runs as the product owner's OS user, so a file, a key on disk or a prompt proves nobody's yes (F-215). A
passkey does: the OS and the hardware sign only after the person's touch, face or PIN (user verification). crissp
asks for one on its own page (crissp secure, rp id localhost) and checks what the browser hands back:

    register(response, expected)        a new passkey (navigator.credentials.create): the Credential to keep
    verify(response, known, expected)   a signature by a known passkey (navigator.credentials.get): the Credential
                                        with its new counter

Both check the clientDataJSON (its type, the origin and exactly the challenge crissp gave, never cross-origin) and
the authenticatorData (the rp id's hash, the user-present and user-verified flags); verify checks the signature over
authenticatorData + SHA-256(clientDataJSON) with the known key (ES256: lib/p256.py, EdDSA: lib/signed.py) and that the
counter went up (when the passkey counts at all). Every refusal is RefusedError, one sentence naming why. The attestation
statement is not checked (crissp asks for none: which device it is proves nothing about who touched it). Nothing
secret is read or kept: a passkey's private key never leaves the device.
"""

import base64
import binascii
import hashlib
import json
from dataclasses import dataclass, replace

import cbor
import p256
import signed

UP, UV, AT = 0x01, 0x04, 0x40  # authenticatorData flags: user present, user verified, attested credential data
_COSE = {"ES256": {1: 2, 3: -7, -1: 1}, "EdDSA": {1: 1, 3: -8, -1: 6}}  # kty, alg, crv
_VERIFY = {"ES256": p256.verify, "EdDSA": signed.verify}
_NO_KEY = "The passkey's public key is no key crissp checks: ES256 or EdDSA (COSE), with its coordinates."


class RefusedError(ValueError):
    """Why the passkey's answer proves nothing: one sentence."""


@dataclass(frozen=True)
class Expected:
    """What crissp asked: the challenge it gave, the origin of its page and the rp id."""

    challenge: bytes
    origin: str
    rp_id: str


@dataclass(frozen=True)
class Credential:
    """A registered passkey: its credential id, its algorithm, its public key (P-256: SEC 1 uncompressed, Ed25519:
    32 bytes) and the last counter it sent."""

    id: bytes
    alg: str
    key: bytes
    counter: int = 0


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def unb64url(text: str) -> bytes:
    """base64url as WebAuthn writes it: its own alphabet, no padding."""
    if any(c in text for c in "+/="):
        raise RefusedError("A field is no base64url without padding.")
    try:
        return base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True)
    except binascii.Error as error:
        raise RefusedError("A field is no base64url without padding.") from error


def _field(response: dict, name: str) -> bytes:
    value = response.get(name)
    if not isinstance(value, str):
        raise RefusedError(f"The {name} is missing or no base64url text.")
    return unb64url(value)


def _client(raw: bytes, kind: str, expected: Expected) -> None:
    try:
        client = json.loads(raw)
    except ValueError as error:
        raise RefusedError("The clientDataJSON is no JSON.") from error
    if not isinstance(client, dict):
        raise RefusedError("The clientDataJSON is no JSON object.")
    wanted = {"type": kind, "origin": expected.origin, "challenge": b64url(expected.challenge)}
    for field, value in wanted.items():
        if client.get(field) != value:
            raise RefusedError(f"The {field} is {client.get(field)!r}, not {value!r}.")
    if client.get("crossOrigin", False) is not False:
        raise RefusedError("The passkey was asked from a cross-origin frame, not from crissp's page itself.")


def _auth(raw: bytes, expected: Expected) -> int:
    """The authenticatorData's counter, once its rp id hash and flags hold."""
    if len(raw) < 37:
        raise RefusedError("The authenticatorData is shorter than 37 bytes.")
    if raw[:32] != hashlib.sha256(expected.rp_id.encode()).digest():
        raise RefusedError(f"The rp id hash is not {expected.rp_id}'s.")
    if not raw[32] & UP:
        raise RefusedError("No user presence: the passkey was not touched.")
    if not raw[32] & UV:
        raise RefusedError("No user verification: the passkey did not ask for the person's fingerprint, face or PIN.")
    return int.from_bytes(raw[33:37], "big")


def _attestation(raw: bytes) -> bytes:
    """The authenticatorData of an attestationObject (a CBOR map with authData as bytes)."""
    try:
        found = cbor.loads(raw)
    except cbor.CborError as error:
        raise RefusedError("The attestationObject is no attestation: a CBOR map with authData.") from error
    if not isinstance(found, dict) or not isinstance(found.get("authData"), bytes):
        raise RefusedError("The attestationObject is no attestation: a CBOR map with authData.")
    return found["authData"]


def _attested(auth: bytes) -> tuple[bytes, object]:
    """The credential id and the COSE key of the attested credential data (after the AAGUID)."""
    if not auth[32] & AT:
        raise RefusedError("The registration holds no credential (no attested credential data).")
    if len(auth) < 55 or len(auth) < 55 + int.from_bytes(auth[53:55], "big"):
        raise RefusedError("The attested credential data is cut off.")
    end = 55 + int.from_bytes(auth[53:55], "big")
    try:
        key, _ = cbor.load_prefix(auth, end)
    except cbor.CborError as error:
        raise RefusedError("The credential public key is no CBOR of WebAuthn's subset.") from error
    return auth[55:end], key


def _coordinates(key: dict, labels: tuple[int, ...]) -> bytes:
    found = [key.get(label) for label in labels]
    if not all(isinstance(c, bytes) and len(c) == 32 for c in found):
        raise RefusedError(_NO_KEY)
    return b"".join(found)


def _cose(key: object) -> tuple[str, bytes]:
    """The algorithm and the public key of a COSE key: ES256 on P-256 or EdDSA on Ed25519."""
    alg = next((a for a, wanted in _COSE.items() if isinstance(key, dict) and wanted.items() <= key.items()), None)
    if alg is None or not isinstance(key, dict):
        raise RefusedError(_NO_KEY)
    if alg == "EdDSA":
        return alg, _coordinates(key, (-2,))
    public = b"\x04" + _coordinates(key, (-2, -3))
    if p256.point(public) is None:
        raise RefusedError("The passkey's P-256 key is no point of the curve.")
    return alg, public


def register(response: dict, expected: Expected) -> Credential:
    """The passkey navigator.credentials.create made, once its answer holds for exactly what crissp asked."""
    _client(_field(response, "clientDataJSON"), "webauthn.create", expected)
    auth = _attestation(_field(response, "attestationObject"))
    counter = _auth(auth, expected)
    credential, key = _attested(auth)
    if _field(response, "id") != credential:
        raise RefusedError("The response's id is not the id of the credential it attests.")
    alg, public = _cose(key)
    return Credential(id=credential, alg=alg, key=public, counter=counter)


def verify(response: dict, known: list[Credential], expected: Expected) -> Credential:
    """The known passkey that signed exactly what crissp asked, with its new counter."""
    credential = _field(response, "id")
    match = next((c for c in known if c.id == credential), None)
    if match is None:
        raise RefusedError("The passkey is unknown: its credential id is none of the registered ones.")
    client = _field(response, "clientDataJSON")
    _client(client, "webauthn.get", expected)
    auth = _field(response, "authenticatorData")
    counter = _auth(auth, expected)
    if not _VERIFY[match.alg](match.key, auth + hashlib.sha256(client).digest(), _field(response, "signature")):
        raise RefusedError("The signature is not the passkey's over exactly this assertion.")
    if (counter or match.counter) and counter <= match.counter:
        raise RefusedError(f"The counter did not go up ({counter} after {match.counter}): the passkey may be a copy.")
    return replace(match, counter=counter)
