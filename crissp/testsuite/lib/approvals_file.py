"""crissp/testsuite/approvals.json: what the product owner approved, and how (F-176, E12-F2-06). One list holds both
kinds: a gate's content (file, sha256, why, by, at, via) and a test's (kind test, item, criterion, path, sha256, route,
by, at). crissp approve writes it, after the product owner's yes; the agents' guard refuses an agent's own write.

    approvals(root)              every entry, [] when the file is not there or not one
    approved(root, rel, data)    the gate approval that holds for this content of the file
    write(root, keep, new)       the entries `keep` holds on to, then the new ones
    Said                         the product owner's yes: the route it came by, who, when, and a platform's signature

Standard library only.
"""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

APPROVALS = "crissp/testsuite/approvals.json"


@dataclass(frozen=True)
class Said:
    """The product owner's yes: the route (Claude Code, Mistral Vibe, terminal, or a platform), by whom, at what time
    (ISO, with its zone), and the platform's signed answer (empty on the other routes)."""

    route: str
    by: str
    at: str
    signed: str = ""


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse(data: bytes | None) -> list[dict]:
    """The entries of an approvals file's content; [] when it is none."""
    try:
        parsed = json.loads(data or b"null")
    except ValueError:
        return []
    items = parsed.get("approvals") if isinstance(parsed, dict) else None
    return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []


def approvals(root: Path) -> list[dict]:
    try:
        return parse((Path(root) / APPROVALS).read_bytes())
    except OSError:
        return []


def approved(root: Path, rel: str, content: bytes | None) -> dict | None:
    """The approval that holds for this content of the file (None when the file is gone: a removal is approved by
    an approval of the file with no sha256)."""
    digest = sha(content) if content is not None else ""
    return next(
        (
            a
            for a in approvals(root)
            if a.get("file") == rel and str(a.get("sha256") or "") == digest and str(a.get("why") or "").strip()
        ),
        None,
    )


def write(root: Path, keep: Callable[[dict], bool], new: list[dict]) -> None:
    """approvals.json: the entries there that `keep` holds on to, then the new ones."""
    target = Path(root) / APPROVALS
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = [a for a in approvals(root) if keep(a)]
    target.write_text(json.dumps({"approvals": kept + new}, indent=1, ensure_ascii=False) + "\n")
