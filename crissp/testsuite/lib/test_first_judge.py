"""Red first, proven (E11-F11-02), the judgement: a new test case is red first only when it is green at HEAD and red on
the code before, each run by the project's own runner. A case red at HEAD proves nothing: a missing dependency makes it
fail on both sides (the false pass of 030cdb4), so it is named, never passed.

    verdict(at_head, at_base)   None (proven), "was never red" (green on both sides) or "could not be run at HEAD"
    Lines(base)                 the lines, each a refusal (lib/refusals.py) of AI-SDLC-014:
                                said(where, verdict, why)   a verdict that is not proven
                                unrun(where, why)           a case no runner could run, or a run that broke
                                outside(rel)                a test file whose path leads out of the base's worktree

Standard library only.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from refusals import refusal

RULE = "AI-SDLC-014"
NEVER_RED = "was never red"
NOT_RUN = "could not be run at HEAD"
TODO = {
    NEVER_RED: "Make it fail without the change (red first), or drop it",
    NOT_RUN: "Make it run and pass at HEAD (its dependencies in its folder's venv or node_modules), then check again",
}
UNRUN = "Give its folder a runner of its own (its venv, its node_modules), then check again"


def verdict(at_head: bool, at_base: bool) -> str | None:
    """None when the case is proven red first (green at HEAD, red at the base); otherwise what is wrong with it."""
    if not at_head:
        return NOT_RUN
    return NEVER_RED if at_base else None


@dataclass(frozen=True)
class Lines:
    """The lines red first says, against one base."""

    base: str

    def said(self, where: str, outcome: str, why: str = "") -> str:
        reason = why or (f"it passes on the code before ({self.base})" if outcome == NEVER_RED else "it fails there")
        return refusal(RULE, where, f"{outcome}: {reason}", TODO[outcome])

    def unrun(self, where: str, why: object) -> str:
        return refusal(RULE, where, f"could not be run: {why}", UNRUN)

    def outside(self, rel: str) -> str:
        return refusal(
            RULE,
            rel,
            f"could not be laid into the base's worktree ({self.base}): a symlink there leads its path out of it",
            "Replace that symlink in a commit of its own, then check again",
        )
