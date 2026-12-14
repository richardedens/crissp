"""A passkey's registration and assertion, verified in the standard library (lib/passkey.py, E12-F2-07): what the
stand-in authenticator (tests/authenticator.py) makes honestly is accepted, and every way it is bent is refused,
naming the reason. Never a real device."""

import base64
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import cbor
import passkey
from authenticator import UP, UV, Authenticator, Bend, b64url, other

ORIGIN = "http://localhost:8766"
RP = "localhost"
CHALLENGE = b"the challenge crissp gave, 32 by"


def expected(challenge: bytes = CHALLENGE) -> passkey.Expected:
    return passkey.Expected(challenge=challenge, origin=ORIGIN, rp_id=RP)


def registered(device: Authenticator) -> passkey.Credential:
    return passkey.register(device.create(CHALLENGE, ORIGIN, RP), expected())


@pytest.mark.parametrize("alg", ["ES256", "EdDSA"])
def test_a_registration_gives_the_credential_and_its_public_key(alg):
    device = Authenticator(alg=alg)
    found = registered(device)
    assert found == passkey.Credential(id=device.credential, alg=alg, key=device.public(), counter=1)


REGISTRATION_BENT = [
    (Bend(type="webauthn.get"), "type"),
    (Bend(origin="http://localhost:9999"), "origin"),
    (Bend(origin="https://evil.example"), "origin"),
    (Bend(challenge=b"another challenge"), "challenge"),
    (Bend(rp_id="evil.example"), "rp id"),
    (Bend(flags=UP), "user verification"),
    (Bend(flags=UV), "user presence"),
    (Bend(cross_origin=True), "cross-origin"),
]


@pytest.mark.parametrize(("bend", "reason"), REGISTRATION_BENT, ids=[r for _, r in REGISTRATION_BENT])
def test_a_bent_registration_is_refused_naming_why(bend, reason):
    device = Authenticator()
    with pytest.raises(passkey.RefusedError, match=reason):
        passkey.register(device.create(CHALLENGE, ORIGIN, RP, bend), expected())


def _attestation(device: Authenticator, auth: bytes) -> dict:
    response = device.create(CHALLENGE, ORIGIN, RP)
    response["attestationObject"] = b64url(cbor.dumps({"fmt": "none", "attStmt": {}, "authData": auth}))
    return response


def _auth_with_key(device: Authenticator, key: bytes, flags: int = UP | UV | 0x40) -> bytes:
    rp_hash = hashlib.sha256(RP.encode()).digest()
    attested = bytes(16) + len(device.credential).to_bytes(2, "big") + device.credential + key
    return rp_hash + bytes([flags]) + (1).to_bytes(4, "big") + attested


@pytest.mark.parametrize(
    ("key", "reason"),
    [
        (cbor.dumps({1: 3, 3: -257, -1: b"n", -2: b"e"}), "ES256 or EdDSA"),
        (cbor.dumps({1: 2, 3: -7, -1: 1, -2: bytes(32), -3: bytes(32)}), "no point"),
        (cbor.dumps({1: 2, 3: -7, -1: 1, -2: b"short", -3: bytes(32)}), "ES256 or EdDSA"),
        (cbor.dumps({1: 1, 3: -8, -1: 6, -2: b"short"}), "ES256 or EdDSA"),
        (cbor.dumps([1, 2]), "ES256 or EdDSA"),
        (b"\xff", "CBOR"),
    ],
)
def test_a_public_key_crissp_cannot_check_is_refused(key, reason):
    device = Authenticator()
    with pytest.raises(passkey.RefusedError, match=reason):
        passkey.register(_attestation(device, _auth_with_key(device, key)), expected())


def test_a_registration_without_attested_credential_data_is_refused():
    device = Authenticator()
    auth = _auth_with_key(device, cbor.dumps(device.cose()), flags=UP | UV)
    with pytest.raises(passkey.RefusedError, match="no credential"):
        passkey.register(_attestation(device, auth), expected())


def test_a_registration_whose_credential_data_is_cut_off_is_refused():
    device = Authenticator()
    auth = _auth_with_key(device, cbor.dumps(device.cose()))[:50]
    with pytest.raises(passkey.RefusedError, match="cut off"):
        passkey.register(_attestation(device, auth), expected())


def test_a_registration_whose_id_is_not_its_credentials_is_refused():
    device = Authenticator()
    response = device.create(CHALLENGE, ORIGIN, RP)
    response["id"] = b64url(b"another id")
    with pytest.raises(passkey.RefusedError, match="id"):
        passkey.register(response, expected())


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"attestationObject": b64url(cbor.dumps([1]))}, "attestation"),
        ({"attestationObject": b64url(cbor.dumps({"fmt": "none", "authData": "text"}))}, "attestation"),
        ({"attestationObject": b64url(b"\xff")}, "attestation"),
        ({"attestationObject": "not+base64url/"}, "base64url"),
        ({"attestationObject": "A"}, "base64url"),
        ({"clientDataJSON": b64url(b"not json")}, "clientDataJSON"),
        ({"clientDataJSON": b64url(b"[1]")}, "clientDataJSON"),
        ({"clientDataJSON": 7}, "base64url"),
    ],
)
def test_a_registration_that_is_not_one_is_refused(change, reason):
    response = Authenticator().create(CHALLENGE, ORIGIN, RP) | change
    with pytest.raises(passkey.RefusedError, match=reason):
        passkey.register(response, expected())


def test_a_registration_without_a_field_is_refused():
    response = Authenticator().create(CHALLENGE, ORIGIN, RP)
    del response["clientDataJSON"]
    with pytest.raises(passkey.RefusedError, match="clientDataJSON"):
        passkey.register(response, expected())


@pytest.mark.parametrize("alg", ["ES256", "EdDSA"])
def test_an_assertion_by_a_known_passkey_is_accepted_and_counts_on(alg):
    device = Authenticator(alg=alg)
    known = registered(device)
    found = passkey.verify(device.get(CHALLENGE, ORIGIN, RP), [known], expected())
    assert found == passkey.Credential(id=device.credential, alg=alg, key=device.public(), counter=2)


def test_a_passkey_that_never_counts_is_accepted():
    """Many passkeys (synced ones) send a counter of 0 every time: with nothing to compare, nothing is refused."""
    device = Authenticator()
    known = passkey.Credential(id=device.credential, alg="ES256", key=device.public(), counter=0)
    found = passkey.verify(device.get(CHALLENGE, ORIGIN, RP, Bend(counter=0)), [known], expected())
    assert found.counter == 0


ASSERTION_BENT = [
    (Bend(tamper=True), "signature"),
    (Bend(type="webauthn.create"), "type"),
    (Bend(origin="http://127.0.0.1:8766"), "origin"),
    (Bend(challenge=b"an old challenge"), "challenge"),
    (Bend(rp_id="evil.example"), "rp id"),
    (Bend(flags=UP), "user verification"),
    (Bend(counter=1), "counter"),
    (Bend(cross_origin=True), "cross-origin"),
]


@pytest.mark.parametrize(("bend", "reason"), ASSERTION_BENT, ids=[r for _, r in ASSERTION_BENT])
def test_a_bent_assertion_is_refused_naming_why(bend, reason):
    device = Authenticator()
    known = registered(device)
    device.get(CHALLENGE, ORIGIN, RP)  # the counter is at 2 now; the known one still says 1
    known = passkey.Credential(id=known.id, alg=known.alg, key=known.key, counter=2)
    with pytest.raises(passkey.RefusedError, match=reason):
        passkey.verify(device.get(CHALLENGE, ORIGIN, RP, bend), [known], expected())


def test_an_assertion_by_an_unknown_passkey_is_refused():
    device = Authenticator()
    known = registered(other(device, 0xBEEF, b"the owner's"))
    with pytest.raises(passkey.RefusedError, match="unknown"):
        passkey.verify(device.get(CHALLENGE, ORIGIN, RP), [known], expected())


def test_an_assertion_signed_by_another_key_under_a_known_id_is_refused():
    device = Authenticator()
    known = registered(device)
    impostor = other(device, 0xBEEF, device.credential)
    with pytest.raises(passkey.RefusedError, match="signature"):
        passkey.verify(impostor.get(CHALLENGE, ORIGIN, RP), [known], expected())


def test_authenticator_data_too_short_is_refused():
    device = Authenticator()
    known = registered(device)
    response = device.get(CHALLENGE, ORIGIN, RP) | {"authenticatorData": b64url(b"short")}
    with pytest.raises(passkey.RefusedError, match="authenticatorData"):
        passkey.verify(response, [known], expected())


def test_a_signature_field_that_is_no_text_is_refused():
    device = Authenticator()
    known = registered(device)
    with pytest.raises(passkey.RefusedError, match="base64url"):
        passkey.verify(device.get(CHALLENGE, ORIGIN, RP) | {"signature": None}, [known], expected())


def test_standard_base64_is_no_base64url():
    with pytest.raises(passkey.RefusedError, match="base64url"):
        passkey.unb64url(base64.b64encode(b"\xfb\xff").decode())
    assert passkey.unb64url(b64url(b"\xfb\xff")) == b"\xfb\xff"


def test_the_challenge_is_exactly_crissps_in_base64url_without_padding():
    device = Authenticator()
    response = device.create(CHALLENGE, ORIGIN, RP)
    client = json.loads(passkey.unb64url(response["clientDataJSON"]))
    client["challenge"] = client["challenge"] + "="
    response["clientDataJSON"] = b64url(json.dumps(client).encode())
    with pytest.raises(passkey.RefusedError, match="challenge"):
        passkey.register(response, expected())
