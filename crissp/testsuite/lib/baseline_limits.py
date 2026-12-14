"""The limits a baseline was taken at (E12-F1-06): a product upgrades to stricter limits without going red on old code.

Each baseline records the hard limits it holds at ("limits": {name: hard}): the quality ratchet's
(crissp/testsuite/quality-baseline.json), each lint folder's per part (lint-baseline.json, "limits": {"functions": ...,
"files": ...}) and the clean parts' (clean-paths.json). When crissp's limits are stricter than the recorded ones
(tightened), crissp repair --yes and the first complete run take in, once and as it is, what is over the new limits,
and record them; on any other change a baseline only shrinks. A recorded limit that went up is a loosened gate
(lib/baseline_moves.py, lib/gatekeep.py). A baseline without a record was taken at the limits before E12-F1-04 (LEGACY).
The quality ratchet's record also names the test files (TEST_FILES, E11-F1-07): one without it was taken before they
were measured.
Standard library only.
"""

import sys
from pathlib import Path

LEGACY = {  # the hard limits before E12-F1-04: what a baseline without a record was taken at
    "ccn": 15,
    "cognitive": 15,
    "nloc": 60,
    "statements": 50,
    "nesting": 4,
    "params": 6,
    "positional": 4,
    "returns": 6,
    "branches": 12,
    "nested_callbacks": 3,
    "file_lines": 500,
    "component_lines": 150,
    "jsx_depth": 6,
    "hooks": 10,
    "public_methods": 20,
    "locals": 15,
    "css_nesting": 3,
    "css_compound": 4,
    "css_specificity": 4,
}
LIMIT_RULES = frozenset(  # the rules whose threshold is one of the limits: what a take-in takes
    {
        # ruff's, as lib/ruff_limits.py sets them
        "C901",
        "PLR0904",
        "PLR0911",
        "PLR0912",
        "PLR0913",
        "PLR0914",
        "PLR0915",
        "PLR0917",
        "PLR1702",
        # ESLint's and stylelint's, as crissp/testsuite/frontend-lint sets them
        "complexity",
        "sonarjs/cognitive-complexity",
        "max-depth",
        "max-lines-per-function",
        "max-lines",
        "max-statements",
        "max-params",
        "@typescript-eslint/max-params",
        "max-nested-callbacks",
        "react/jsx-max-depth",
        "max-nesting-depth",
        "selector-max-compound-selectors",
        "selector-max-specificity",
    }
)


QUALITY_KINDS = {"complex": "ccn", "cognitive": "cognitive", "long_files": "file_lines"}  # the ratchet's, by limit
LINT_PARTS = ("functions", "files")  # a lint folder's parts: lib/ruff_hold.py's per function, lib/lint_ratchet.py's
TEST_FILES = "test_file_lines"  # E11-F1-07 (D-23): the quality ratchet's record that it holds the test files too


def hard_of(limits_held: dict) -> dict[str, int]:
    """The record of the limits that hold (lib/limits.py's, the project's stricter ones): each one's hard limit."""
    return {name: limit.hard for name, limit in sorted(limits_held.items())}


def quality_record(limits_held: dict) -> dict[str, int]:
    """The quality ratchet's record: the limits that hold, and that the test files are held at the file limit (D-23). A
    record without it was taken before test files were measured: the next run takes in the long ones, once."""
    hard = hard_of(limits_held)
    return {**hard, TEST_FILES: hard["file_lines"]}


def held(root: Path) -> dict[str, int]:
    """The record of the limits that hold for the project now: crissp's, or its suites.json's stricter ones (crissp's
    when suites.json cannot be read: the run says why)."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import project  # here, not at the top: what holds is the project's; the rest of this module is pure

    try:
        conf = project.load(root)["complexity"]
    except project.ConfigError:
        conf = project.limits.parse(None)
    return hard_of(conf["limits"])


def _whole(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def recorded(value) -> dict[str, int]:
    """A baseline's record of its limits; the limits before E12-F1-04 when it has none (or no record of whole numbers)."""
    if isinstance(value, dict) and value and all(_whole(v) for v in value.values()):
        return dict(value)
    return dict(LEGACY)


def tightened(now: dict[str, int], was: dict[str, int]) -> list[str]:
    """The limits that are stricter now than the record (or that it does not name: a new measure)."""
    return sorted(name for name, hard in now.items() if name not in was or hard < was[name])


def raised(before: dict[str, int], after: dict[str, int]) -> list[str]:
    """The recorded limits that went up, or that the record dropped: a loosened gate."""
    return sorted(name for name, hard in before.items() if name not in after or after[name] > hard)


def limit_rule(rule: str) -> bool:
    return rule in LIMIT_RULES
