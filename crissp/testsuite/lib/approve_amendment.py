"""crissp approve amendment [<id>] (E11-F11-07, D-11, TEST-ROLE-003): the product owner applies an amendment of a PBI
that an agent proposed with the crissp tool's amend (lib/backlog_amend.py). It shows each field now and proposed, and
why, and writes the amendment into the PBI only after their yes on crissp approve's route (lib/approval_route.py):
their agent's own question tool, a terminal with a person at it, or a trusted platform's signature. Without an id,
every waiting amendment is in one question and one yes.

    crissp approve amendment [<id>]
    crissp approve amendment [<id>] --by "Name <email>" --via <platform> --answer <signed answer>

Standard library only.
"""

import os
import shlex
import sys
from pathlib import Path

import asked
import backlog_amend as ba
from approval_route import ASK, Asking, Yes, options, said

USAGE = (
    "usage: crissp approve amendment [<id>] "
    '[--by "Name <email>" --via <platform> --answer <its signed answer>] (an id: E2-F1-03; none: every one waiting)'
)
PLATFORM = ("by", "via", "answer")
OPTIONS = ("--by", "--via", "--answer")


def _named(words: list[str], yes: Yes) -> str | None:
    """The PBI the command's words name ("": every one), when they and a platform's flags are complete; else None."""
    platform = yes.platform
    if len(words) > 1 or (platform is not None and not all(platform.get(k) for k in PLATFORM)):
        return None
    return words[0].strip().upper() if words else ""


def shown(waits: list[ba.Waiting]) -> str:
    """Each amendment: the PBI, why, and each field now and proposed."""
    lines = []
    for pbi in waits:
        for amendment in pbi.amendments:
            lines.append(f"{pbi.id} ({pbi.file}), proposed {amendment.date}. Why: {amendment.why}")
            lines += [f"  {c.label} now: {c.old or '(none)'}" for c in ba.changes(pbi.block, amendment)]
            lines += [f"  {c.label} proposed: {c.new}" for c in ba.changes(pbi.block, amendment)]
    return "\n".join(lines)


def _asking(snap: ba.Snapshot, pbi: str, waits: list[ba.Waiting]) -> Asking:
    """The one question, from the snapshot the waits were read from: what the product owner approves (and a platform
    signs) is those epic files' bytes, proposals in them."""
    root = snap.root
    contents = [(rel, snap.files[rel]) for rel in sorted({w.file for w in waits})]
    why = f"amend {', '.join(w.id for w in waits)}"
    code = asked.code(contents, why)
    text = f"crissp approve {code}: apply, as the product owner, these amendments?\n{shown(waits)}\nWhy: {why}"
    again = " ".join(shlex.quote(p) for p in ("crissp", "approve", "amendment", pbi) if p)
    return Asking(root, contents, why, text, again, lambda: asked.heard(root, text))


def approve(root: Path, words: list[str], yes: Yes = ASK, *, out=sys.stdout) -> int:
    """Apply the waiting amendment of one PBI (words: its id), or of every one (no words), after the product owner's
    yes."""
    pbi = _named(words, yes)
    if pbi is None:
        print(USAGE, file=out)
        return 2
    try:
        snap = ba.snapshot(root)  # one read: the question, its hash and the write all come from it
        waits = ba.waiting(snap, pbi)
    except LookupError as e:
        print(e, file=out)
        return 1
    if not waits:
        print(f"No amendment of {pbi or 'any PBI'} waits (the crissp tool's amend proposes one).", file=out)
        return 1
    asking = _asking(snap, pbi, waits)
    yes_said = said(asking, yes, out)
    if yes_said is None:
        return 1
    try:
        done = ba.write_applied(snap, waits, yes_said)
    except ValueError as e:  # the yes holds for what the question showed, never for a proposal written since
        print(f"Not applied: {e}", file=out)
        return 1
    for line in done:
        print(line, file=out)
    print(f"Commit {', '.join(sorted({w.file for w in waits}))}.", file=out)
    return 0


def main(argv: list[str], root: Path | None = None) -> int:
    """crissp approve amendment [<id>] [--by "Name <email>" --via <platform> --answer <signed answer>]"""
    root = Path(root or os.environ.get("CRISSP_ROOT") or os.getcwd()).resolve()
    given, words = options(argv, OPTIONS)
    return approve(root, words, Yes(platform=given) if given else ASK)
