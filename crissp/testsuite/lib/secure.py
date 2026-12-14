"""crissp secure: the page that registers the project's passkey (E12-F2-07, D-10), its two routes.

The dashboard (lib/serve.py) serves the page at http://localhost:<port>/secure (rp id localhost: WebAuthn takes no IP
address) and hands its POSTs here, only from that origin:

    POST /secure/begin      the options for navigator.credentials.create (rp, user, a challenge, ES256 and EdDSA),
                            and, when approvers.json as committed has owners, a second challenge with their credential
                            ids for navigator.credentials.get: an owner's touch first
    POST /secure/register   {"challenge", "credential": create's answer, "owner": {"challenge", "assertion"}}: the
                            passkey verified (lib/passkey.py, user verification required) and written into
                            approvers.json as an owner (lib/owners.py)

A challenge holds once and for five minutes. A new owner needs an existing owner's touch, checked against
approvers.json as committed; the first owner has none to ask. Either way approvers.json is a gate (lib/gatekeep.py):
it holds once the product owner approves it (crissp approve, at a terminal for the first) and commits it.
"""

import datetime
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import approval_route
import approvers
import owners
import passkey

RP_ID = "localhost"
TTL = 300  # seconds a challenge holds
MAX_BODY = 64 * 1024
ROUTES = ("/secure/begin", "/secure/register")
ALGORITHMS = (-7, -8)  # COSE: ES256, EdDSA


@dataclass(frozen=True)
class Sources:
    """Where the routes get the time, the person at this machine and random bytes (the tests stand them in)."""

    now: Callable[[], float] = time.time
    person: Callable[[Path], str] = approval_route.who
    token: Callable[[int], bytes] = secrets.token_bytes


REAL = Sources()


class Secure:
    """The routes for one project; the challenges given are kept in memory, never on disk."""

    def __init__(self, root: Path, sources: Sources = REAL) -> None:
        self.root = root
        self._now, self._person, self._token = sources.now, sources.person, sources.token
        self._given: dict[bytes, float] = {}
        self._lock = threading.Lock()

    def _give(self) -> str:
        challenge = self._token(32)
        with self._lock:
            self._given[challenge] = self._now()
        return passkey.b64url(challenge)

    def _take(self, text: object) -> bytes:
        """A challenge this page gave in the last five minutes, used up now."""
        try:
            challenge = passkey.unb64url(text) if isinstance(text, str) else b""
        except passkey.RefusedError:
            challenge = b""
        with self._lock:
            given = self._given.pop(challenge, None)
        if given is None or self._now() - given > TTL:
            raise passkey.RefusedError("The challenge is none this page gave in the last five minutes, or used.")
        return challenge

    def _owners(self) -> list[owners.Owner]:
        return owners.read(approvers.committed(self.root))

    def begin(self) -> dict:
        person, known = self._person(self.root), self._owners()
        ids = [passkey.b64url(o.credential.id) for o in known]
        return {
            "rp": {"id": RP_ID, "name": "crissp"},
            "person": person,
            "user": {"id": passkey.b64url(self._token(16)), "name": person, "displayName": person},
            "challenge": self._give(),
            "algorithms": list(ALGORITHMS),
            "owner": {"challenge": self._give(), "credentials": ids} if known else None,
        }

    def _touched(self, owner: object, known: list[owners.Owner], origin: str) -> None:
        """An owner's passkey signed the owner challenge: a new owner is that owner's yes."""
        if not isinstance(owner, dict) or not isinstance(owner.get("assertion"), dict):
            raise passkey.RefusedError("A new passkey needs an owner's touch: approvers.json as committed has owners.")
        expected = passkey.Expected(self._take(owner.get("challenge")), origin, RP_ID)
        passkey.verify(owner["assertion"], [o.credential for o in known], expected)

    def register(self, body: dict, origin: str) -> dict:
        known = self._owners()
        if known:
            self._touched(body.get("owner"), known, origin)
        expected = passkey.Expected(self._take(body.get("challenge")), origin, RP_ID)
        if not isinstance(body.get("credential"), dict):
            raise passkey.RefusedError("The credential is no answer of navigator.credentials.create.")
        found = passkey.register(body["credential"], expected)
        at = datetime.datetime.fromtimestamp(self._now(), datetime.UTC).isoformat(timespec="seconds")
        owner = owners.Owner(person=self._person(self.root), credential=found, at=at)
        path = self.root / owners.APPROVERS
        text = owners.with_owner(path.read_bytes() if path.is_file() else None, owner)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        approve = f'crissp approve {owners.APPROVERS} --why "the passkey of {owner.person}"'
        return {
            "person": owner.person,
            "credential": passkey.b64url(found.id),
            "alg": found.alg,
            "file": owners.APPROVERS,
            "next": f"{owners.APPROVERS} is a gate: approve it at a terminal ({approve}) and commit it.",
        }

    def answer(self, path: str, body: object, origin: str) -> tuple[int, dict]:
        """The route's status and answer; a refusal is a 400 that says why, and writes nothing."""
        if path not in ROUTES:
            return 404, {"error": "not found"}
        if not isinstance(body, dict):
            return 400, {"error": "The request is no JSON object."}
        try:
            return 200, self.begin() if path == ROUTES[0] else self.register(body, origin)
        except (passkey.RefusedError, owners.OwnerError) as error:
            return 400, {"error": str(error)}
