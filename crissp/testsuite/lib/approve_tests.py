"""crissp approve test <item> [<criterion>] (E12-F2-06, D-09 (3)): the product owner approves an item's tests as the
specification. It shows what is approved (the cases or the journey's words, and the hash), and it writes the kind-test
entries to approvals.json only after their yes on crissp approve's route (lib/approval_route.py): their agent's own
question tool, a terminal with a person at it, or a trusted platform's signature. There is no other route.

    crissp approve test <item> [<criterion>]
    crissp approve test <item> [<criterion>] --by "Name <email>" --via <platform> --answer <signed answer>

Standard library only.
"""

import os
import shlex
import sys
from pathlib import Path

import approvals_file
import approved_tests as at
import asked
from approval_route import ASK, Asking, Yes, options, said

USAGE = (
    "usage: crissp approve test <item> [<criterion>] "
    '[--by "Name <email>" --via <platform> --answer <its signed answer>] (an item: E2-F1-03, a criterion: AC-1)'
)
PLATFORM = ("by", "via", "answer")


def question(wanted: list[at.Wanted], why: str) -> str:
    code = asked.code(at.contents(wanted), why)
    return f"crissp approve {code}: approve, as the product owner, these tests?\n{at.shown(wanted)}\nWhy: {why}"


def _asking(root: Path, item: str, criterion: str, wanted: list[at.Wanted]) -> Asking:
    why = at.why(item, criterion)
    asking = question(wanted, why)
    again = " ".join(shlex.quote(p) for p in ("crissp", "approve", "test", item, criterion) if p)
    return Asking(root, at.contents(wanted), why, asking, again, lambda: asked.heard(root, asking))


def _named(words: list[str], yes: Yes) -> tuple[str, str] | None:
    """The item and the criterion ("": every one) the command's words name, when they and a platform's flags are
    complete; else None."""
    platform = yes.platform
    if not 1 <= len(words) <= 2 or (platform is not None and not all(platform.get(k) for k in PLATFORM)):
        return None
    item, criterion = words[0], words[1] if len(words) > 1 else ""
    return (item, criterion) if at.valid(item, criterion) else None


def _record(root: Path, wanted: list[at.Wanted], yes_said: approvals_file.Said, out) -> None:
    new = at.entries(wanted, yes_said)
    approvals_file.write(root, lambda a: not at.replaces(new, a), new)
    for e in new:
        print(
            f"approved {e['item']} {e['criterion']}: {e['path']} ({e['sha256'][:12]}) by {e['by']} ({e['route']})",
            file=out,
        )
    print(f"Commit {approvals_file.APPROVALS} with the tests.", file=out)


def approve(root: Path, words: list[str], yes: Yes = ASK, *, out=sys.stdout) -> int:
    """Record the product owner's approval of an item's tests (words: the item, and a criterion or none for every
    one) as they are now."""
    named = _named(words, yes)
    if named is None:
        print(USAGE, file=out)
        return 2
    item, criterion = named
    wanted = at.wanted(root, item, criterion)
    if not wanted:
        print(f"No tests of {item} {criterion} (tests/api/{item}.json, tests/ui/{item}[-<screen>].json).", file=out)
        return 1
    yes_said = said(_asking(root, item, criterion, wanted), yes, out)
    if yes_said is None:
        return 1
    _record(root, wanted, yes_said, out)
    return 0


OPTIONS = ("--by", "--via", "--answer")


def main(argv: list[str], root: Path | None = None) -> int:
    """crissp approve test <item> [<criterion>] [--by "Name <email>" --via <platform> --answer <signed answer>]"""
    root = Path(root or os.environ.get("CRISSP_ROOT") or os.getcwd()).resolve()
    given, words = options(argv, OPTIONS)
    return approve(root, words, Yes(platform=given) if given else ASK)
