"""The project's owners: their passkeys, in crissp/testsuite/approvers.json (E12-F2-07, D-10).

crissp secure registers a passkey for the person at this machine and writes it here, beside the platforms the project
trusts (lib/approvers.py), which it keeps as they are:

    {"approvers": [...], "owners": [{"person": "Name <email>", "credential": "<the credential id, base64url>",
                                     "alg": "ES256" | "EdDSA", "key": "<the public key, standard base64>",
                                     "counter": <its counter at registration>, "at": "<when, ISO 8601 UTC>"}]}

Only public keys: nothing secret is kept. approvers.json is a gate (lib/gatekeep.py), so an owner holds once approved
and committed, and crissp trusts only the owners of the committed file (approvers.committed).

    read(data)               the owners an approvers.json names, skipping any entry crissp cannot check
    with_owner(data, owner)  the file again with one more owner (OwnerError when it is no JSON object, or the
                             passkey is an owner already)
"""

import base64
import binascii
import json
from dataclasses import dataclass

import approvers
import passkey

APPROVERS = approvers.APPROVERS


class OwnerError(ValueError):
    """Why the owner cannot be written: one sentence."""


@dataclass(frozen=True)
class Owner:
    person: str
    credential: passkey.Credential
    at: str


def _owner(entry: object) -> Owner | None:
    if not isinstance(entry, dict) or entry.get("alg") not in ("ES256", "EdDSA"):
        return None
    texts = all(isinstance(entry.get(f), str) for f in ("person", "credential", "key", "at"))
    if not texts or type(entry.get("counter")) is not int:
        return None
    try:
        found = passkey.Credential(
            id=passkey.unb64url(entry["credential"]),
            alg=entry["alg"],
            key=base64.b64decode(entry["key"], validate=True),
            counter=entry["counter"],
        )
    except (passkey.RefusedError, binascii.Error):
        return None
    return Owner(person=entry["person"], credential=found, at=entry["at"])


def _data(data: bytes | None) -> object:
    try:
        return json.loads(data or b"{}")
    except ValueError:
        return None


def read(data: bytes | None) -> list[Owner]:
    found = _data(data)
    entries = found.get("owners") if isinstance(found, dict) else None
    return [o for o in map(_owner, entries if isinstance(entries, list) else []) if o is not None]


def entry(owner: Owner) -> dict:
    c = owner.credential
    found = {"person": owner.person, "credential": passkey.b64url(c.id), "alg": c.alg}
    return found | {"key": base64.b64encode(c.key).decode(), "counter": c.counter, "at": owner.at}


def with_owner(data: bytes | None, owner: Owner) -> str:
    """approvers.json's text with this owner added after the others; everything else in it stays."""
    found = _data(data)
    if not isinstance(found, dict):
        raise OwnerError(f"{APPROVERS} is no JSON object: crissp leaves it as it is.")
    if any(o.credential.id == owner.credential.id for o in read(data)):
        raise OwnerError("This passkey is an owner already.")
    listed = found.get("owners") if isinstance(found.get("owners"), list) else []
    return json.dumps(found | {"owners": [*listed, entry(owner)]}, indent=2) + "\n"
