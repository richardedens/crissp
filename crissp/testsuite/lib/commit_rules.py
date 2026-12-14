"""The one table of the commit's rules (E11-F11-02, A-12): the commit hook and crissp check run the same rules, so the two
never disagree.

    Rule(name, check, engine_too, kind, over_range)
                                          check(root, changes, base) -> lines; engine_too: it holds crissp's own
                                          checkout too (A-18, every rule but gatekeep: this checkout is held by its
                                          own review); kind refuse (stops the commit or the check) or review (a note
                                          check shows); over_range: the check crissp check runs over the commits
                                          since base instead (none: the same check)
    Verdict(refused, notes)               what the rules said: refused stops, notes are shown
    STAGED                                gatekeep (F-176), touch (E11-F2-01: crissp's limits), test_first.structural
                                          (E11-F10-13: a change has a test, tests apart from the code; since
                                          a commit, tests apart are judged per commit, E11-F11-02 AC-16)
    staged(root)                          the rules over what is staged: the commit hook
    since(root, base)                     the rules over the changes from base to HEAD: crissp check
    refusal(rule, where, wrong, todo)     the one form of a refusal (lib/refusals.py)

guards.commit_problems runs before these, outside the table (its question is another). Red first (test_first.red_first)
is no rule here: it runs tests, so only crissp check's run calls it, never the hook and never --plan. Standard library
only.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatekeep  # F-176: the gates are the product owner's
import guards
import test_first  # E11-F10-13: a change has a test, and tests apart from the code
import test_first_commits  # E11-F11-02 AC-16: tests apart from the code, per commit since the last green one
import touch  # E11-F2-01: each changed function judged against crissp's limits
from refusals import refusal

REFUSE, REVIEW = "refuse", "review"


@dataclass(frozen=True)
class Rule:
    """One rule of the commit: its name, its check (root, changes, base) -> lines, whether it holds crissp's own
    checkout too, whether what it says refuses or is a note to review, and the check over the commits since a base
    when that is another (crissp check)."""

    name: str
    check: Callable[..., list[str]]
    engine_too: bool
    kind: str = REFUSE
    over_range: Callable[..., list[str]] | None = None

    def staged_check(self) -> Callable[..., list[str]]:
        return self.check

    def range_check(self) -> Callable[..., list[str]]:
        return self.over_range or self.check


@dataclass
class Verdict:
    """What the rules said: the refusals, which stop the commit or the check, and the notes, which are shown."""

    refused: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _gatekept(root: Path, changes, base: str) -> list[str]:
    return gatekeep.check(root, changes)


def _touched(root: Path, changes, base: str) -> list[str]:
    return touch.check(root, changes)


STAGED = (
    Rule("gatekeep.check", _gatekept, engine_too=False),
    Rule("touch.check", _touched, engine_too=True),
    Rule("test_first.structural", test_first.structural, engine_too=True, over_range=test_first_commits.structural),
)


def judged(root: Path, changes, base: str, pick: Callable[[Rule], Callable] = Rule.staged_check) -> Verdict:
    """Every rule of the table over the changes, by the check pick chooses of each, each refusal and note collected
    (A-14: one red never hides another)."""
    engine, verdict = guards.is_engine(root), Verdict()
    for rule in (r for r in STAGED if r.engine_too or not engine):
        said = pick(rule)(root, changes, base)
        (verdict.refused if rule.kind == REFUSE else verdict.notes).extend(said)
    return verdict


def staged(root: Path) -> Verdict:
    """The rules over what is staged for the commit (the commit hook)."""
    return judged(root, gatekeep.staged(root), "HEAD")


def since(root: Path, base: str) -> Verdict:
    """The rules over the changes from base to HEAD (crissp check, since the last green commit)."""
    return judged(root, gatekeep.since(root, base), base, Rule.range_check)


__all__ = ["REFUSE", "REVIEW", "STAGED", "Rule", "Verdict", "judged", "refusal", "since", "staged"]
