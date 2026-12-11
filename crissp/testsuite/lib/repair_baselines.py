"""What crissp repair (lib/repair.py) puts in place in the lint baselines (F-155, E11-F1-06): a frontend_lint step
without one gets it from what the lint finds now, and a baseline from before the rules a newer crissp brings takes them
in, once. Standard library only; it never imports repair.py.
"""

from pathlib import Path

import lint_start  # F-155: the lint baseline of every frontend_lint step, shared with crissp lint
from repair_kit import Repair, brought_in, is_engine


def fix_lint_baseline(root: Path) -> Repair | None:
    """F-155: a frontend_lint step without a lint baseline: written from what the lint finds now, so a project that
    already has code is green at once and its findings only go down. main() writes it after the other repairs, so a
    frontend-lint step fix_suites just added gets one too."""
    if not brought_in(root) or is_engine(root):
        return None
    found = {  # E11-F1-06: a baseline from before the rules a newer crissp brings takes them in, once
        "no lint baseline for {} → written from what the lint finds now": lint_start.pending(root),
        "the lint baseline of {} was taken at looser limits or before the rules a newer crissp brings → what is over "
        "them taken in once": lint_start.untaken(root),  # E12-F1-06
    }
    said = "; ".join(text.format(", ".join(keys)) for text, keys in found.items() if keys)
    if not said:
        return None
    return Repair("lint-base", f"{said} (commit {lint_start.lint_ratchet.BASELINE})", lambda: None)


def write_lint_baselines(root: Path, env: dict, lint) -> None:
    """F-155: after the other repairs, so a frontend-lint step a repair just added gets its baseline too."""
    if fix_lint_baseline(root):
        lint(root, env)
