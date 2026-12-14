"""A stand-in authenticator for the passkey tests (E12-F2-07): a P-256 (or Ed25519) test key pair in Python that
answers navigator.credentials.create and .get the way a browser hands them to crissp secure's page, as JSON of
base64url fields. Never a real device, browser or person: what it signs is chosen by the test (Bend)."""

import base64
import hashlib
import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import cbor
import p256
import signed

UP, UV, AT = 0x01, 0x04, 0x40


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


@dataclass(frozen=True)
class Bend:
    """What the authenticator or the page gets wrong on purpose; the defaults are a person's honest touch."""

    type: str = ""
    origin: str = ""
    challenge: bytes | None = None
    rp_id: str = ""
    flags: int = UP | UV
    counter: int | None = None
    cross_origin: bool = False
    tamper: bool = False


HONEST = Bend()


@dataclass
class Authenticator:
    """One passkey: its secret, its credential id and its counter (each signature counts one up)."""

    secret: int = 0x1234567890ABCDEF
    credential: bytes = b"stand-in credential"
    counter: int = 0
    alg: str = "ES256"

    def public(self) -> bytes:
        if self.alg == "EdDSA":
            return signed.public_key(self.secret.to_bytes(32, "big"))
        return p256.public_key(self.secret)

    def cose(self) -> dict:
        public = self.public()
        if self.alg == "EdDSA":
            return {1: 1, 3: -8, -1: 6, -2: public}
        return {1: 2, 3: -7, -1: 1, -2: public[1:33], -3: public[33:]}

    def _sign(self, message: bytes) -> bytes:
        if self.alg == "EdDSA":
            return signed.sign(self.secret.to_bytes(32, "big"), message)
        k = int.from_bytes(hashlib.sha256(self.secret.to_bytes(32, "big") + message).digest(), "big") % p256.N
        return p256.sign(self.secret, message, k or 1)

    def _data(self, kind: str, challenge: bytes, origin: str, bend: Bend) -> bytes:
        client = {
            "type": bend.type or kind,
            "challenge": b64url(challenge if bend.challenge is None else bend.challenge),
            "origin": bend.origin or origin,
        }
        if bend.cross_origin:
            client["crossOrigin"] = True
        return json.dumps(client).encode()

    def _auth(self, rp_id: str, bend: Bend, attested: bytes = b"") -> bytes:
        self.counter += 1
        count = self.counter if bend.counter is None else bend.counter
        rp_hash = hashlib.sha256((bend.rp_id or rp_id).encode()).digest()
        return rp_hash + bytes([bend.flags | (AT if attested else 0)]) + count.to_bytes(4, "big") + attested

    def create(self, challenge: bytes, origin: str, rp_id: str, bend: Bend = HONEST) -> dict:
        attested = bytes(16) + len(self.credential).to_bytes(2, "big") + self.credential + cbor.dumps(self.cose())
        auth = self._auth(rp_id, bend, attested)
        attestation = cbor.dumps({"fmt": "none", "attStmt": {}, "authData": auth})
        client = self._data("webauthn.create", challenge, origin, bend)
        return {
            "id": b64url(self.credential),
            "clientDataJSON": b64url(client),
            "attestationObject": b64url(attestation),
        }

    def get(self, challenge: bytes, origin: str, rp_id: str, bend: Bend = HONEST) -> dict:
        client = self._data("webauthn.get", challenge, origin, bend)
        auth = self._auth(rp_id, bend)
        signature = self._sign(auth + hashlib.sha256(client).digest())
        if bend.tamper:
            signature = self._sign(auth + hashlib.sha256(client + b" ").digest())
        return {
            "id": b64url(self.credential),
            "clientDataJSON": b64url(client),
            "authenticatorData": b64url(auth),
            "signature": b64url(signature),
        }


def other(authenticator: Authenticator, secret: int, credential: bytes) -> Authenticator:
    """Another passkey of the same kind."""
    return replace(authenticator, secret=secret, credential=credential, counter=0)
