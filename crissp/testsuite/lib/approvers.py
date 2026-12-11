"""The product owner's yes, given on a platform the project trusts (F-203): where the agent has no session log of its
own and no terminal, as in an agent's container. The platform asks the product owner crissp's own question and signs
their answer; crissp approve checks the signature and records the approval like any other.

    crissp approve <file>... --why "..." --by "Name <email>" --via <platform> --answer <the signed answer>

The signed answer is the platform's token (lib/signed.py, the same as a signed baseline): base64url(payload) "."
base64url(Ed25519 signature over exactly the payload's bytes), without padding. The payload is canonical JSON (UTF-8,
keys sorted, no whitespace, non-ASCII as is):

    {"approval": "A-xxxxxxxx", "at": "2026-12-06T10:00:00+00:00", "by": "Name <email>",
     "files": {"<path>": "<sha256 of its content now, hex; empty for a removal>"}, "via": "<platform>", "why": "..."}

The key is one the project trusts for that platform in crissp/testsuite/approvers.json, as committed (the same file
and the same entries a signed baseline writes):

    {"approvers": [{"via": "<platform>", "key": "<the 32-byte public key, standard base64>"}]}

That file is a gate (lib/gatekeep.py): it holds only as approved (by the product owner in their own question or at
their terminal, or by crissp init for the key --trust gave it), never with a signed answer, so an agent never trusts
a key of its own. The answer holds for exactly crissp's question now (its approval id, every file's content, the reason), for
the person and platform named in the flags, and for 24 hours. Standard library only.
"""

import datetime
import hashlib
import json
import subprocess
from pathlib import Path

import asked
import signed

APPROVERS = "crissp/testsuite/approvers.json"
FIELDS = ("approval", "at", "by", "files", "via", "why")
MAX_AGE = datetime.timedelta(hours=24)
SKEW = datetime.timedelta(minutes=5)  # the platform's clock and this machine's may differ a little


class RefusedError(Exception):
    """Why the signed answer approves nothing: one sentence."""


def entries(trust: bytes | None) -> list[tuple[str, str]]:
    """(platform, key) for every entry approvers.json names, as written (a key that is no key is left to the caller)."""
    try:
        data = json.loads(trust or b"null")
    except ValueError:
        return []
    items = data.get("approvers") if isinstance(data, dict) else None
    found = items if isinstance(items, list) else []
    return [
        (e["via"], e["key"])
        for e in found
        if isinstance(e, dict) and isinstance(e.get("via"), str) and isinstance(e.get("key"), str)
    ]


def named(trust: bytes | None, via: str) -> list[str]:
    """The keys approvers.json names for this platform."""
    return [key for name, key in entries(trust) if name == via]


def committed(root: Path) -> bytes | None:
    """The trusted approvers as committed (HEAD): a key written into the working tree is trusted by nobody."""
    done = subprocess.run(["git", "-C", str(root), "show", f"HEAD:{APPROVERS}"], capture_output=True, check=False)
    return done.stdout if done.returncode == 0 else None


def _payload(data: bytes) -> dict:
    payload = signed.payload_of(data)
    ok = payload is not None and sorted(payload) == list(FIELDS)
    ok = ok and all(isinstance(payload[f], str) for f in FIELDS if f != "files")
    ok = ok and isinstance(payload["files"], dict) and all(isinstance(v, str) for v in payload["files"].values())
    if not ok:
        raise RefusedError(f"The answer's payload is not canonical JSON with {', '.join(FIELDS)}.")
    return payload


def _when(at: str, now: datetime.datetime) -> datetime.datetime:
    try:
        when = datetime.datetime.fromisoformat(at)
    except ValueError:
        when = None
    if when is None or when.tzinfo is None:
        raise RefusedError(f"The answer's time {at!r} is not an ISO time with its zone.")
    if when > now + SKEW:
        raise RefusedError(f"The answer's time {at} is in the future.")
    if when < now - MAX_AGE:
        raise RefusedError(f"The answer expired: given at {at}, more than 24 hours ago; ask again.")
    return when


def _same_question(payload: dict, files: list[tuple[str, bytes | None]], why: str, *, by: str, via: str) -> None:
    if payload["via"] != via:
        raise RefusedError(f"The answer was given via {payload['via']}, not via {via}.")
    if payload["by"] != by:
        raise RefusedError(f"The answer was given by {payload['by']}, not by {by} (--by).")
    if payload["why"] != why:
        raise RefusedError(f"The answer approves another reason ({payload['why']!r}), not {why!r}.")
    if sorted(payload["files"]) != sorted(rel for rel, _ in files):
        raise RefusedError(f"The answer approves other files ({', '.join(sorted(payload['files']))}).")
    for rel, data in files:
        if payload["files"][rel] != (hashlib.sha256(data).hexdigest() if data is not None else ""):
            raise RefusedError(f"{rel} is not what was approved in {via}: it changed after the answer; ask again.")
    want = asked.code(files, why)
    if payload["approval"] != want:
        raise RefusedError(f"The answer approves {payload['approval']}, but crissp asks {want} for these files now.")


def _signed_payload(trust: bytes | None, via: str, answer: str) -> dict:
    """The answer's payload, if an approver trusted for the platform signed it; else RefusedError, with why."""
    trusted = [key for key in map(signed.key_bytes, named(trust, via)) if key is not None]
    if not trusted:
        raise RefusedError(f"No approver is trusted for {via}: {APPROVERS}, as committed, names no key for it.")
    parts = signed.parts(answer)
    if parts is None:
        raise RefusedError(
            "The answer is not a signed answer: base64url of the payload, a dot, base64url of the signature."
        )
    data, signature = parts
    if not any(signed.verify(key, data, signature) for key in trusted):
        raise RefusedError(f"The answer's signature is not from an approver trusted for {via}.")
    return _payload(data)


def verify(
    trust: bytes | None,
    files: list[tuple[str, bytes | None]],
    why: str,
    *,
    signer: dict,
    now: datetime.datetime,
) -> datetime.datetime:
    """When the product owner said yes, if the signed answer approves exactly these files' contents now, for this
    reason, by this person, via this platform; else RefusedError, with why. signer: by, via and the signed answer."""
    if any(rel == APPROVERS for rel, _ in files):
        raise RefusedError(
            f"{APPROVERS} is approved only by the product owner in their own question or at their terminal, never "
            "with a signed answer."
        )
    payload = _signed_payload(trust, signer["via"], signer["answer"])
    _same_question(payload, files, why, by=signer["by"], via=signer["via"])
    return _when(payload["at"], now)
