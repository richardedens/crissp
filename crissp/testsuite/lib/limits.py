"""crissp's limits for readable code, in one place (E11-F1-01): every check reads them from here.

    python3 crissp/testsuite/lib/limits.py      print the limits that hold for the project, as JSON

Each measure has a target (what an agent aims for) and a hard limit (what the checks refuse). The limits are crissp's:
a project may make one stricter in suites.json, never looser, whoever approves it:

    "complexity": {"limits": {"ccn": 12, "nloc": 40}, "on_touch": "strict"}

on_touch says what a changed function that was already over a limit must do: "simpler" (the default: strictly simpler
on one measure, worse on none) or "strict" (within the hard limits). The older suites.json `audit.quality.complexity`
still tightens the cyclomatic complexity; it may not loosen it either.

steps (E11-F6-02) are deadlines for the functions that were over the limits before: past each date, no function may
be above that step's ceiling (its cyclomatic or cognitive complexity; the quality step names those that are):

    "complexity": {"steps": [{"ceiling": 50, "by": "2027-03-01"}, {"ceiling": 30, "by": "2027-09-01"}]}

A ceiling is at least the limits (at them, the last step); a step may only come down or forward (tightened: the
product owner approves a later date or a higher ceiling, lib/gatekeep.py). Standard library only.
"""

import datetime
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple


class Limit(NamedTuple):
    target: int
    hard: int
    what: str


CRISSP = {
    "ccn": Limit(10, 15, "cyclomatic complexity of a function (its branches)"),
    "cognitive": Limit(10, 15, "cognitive complexity of a function (nesting counts extra)"),
    "nloc": Limit(40, 60, "lines of code in a function, blank lines and comments left out"),
    "statements": Limit(30, 50, "statements in a function"),
    "nesting": Limit(3, 4, "blocks nested in a function"),
    "params": Limit(4, 6, "parameters of a function (more: one typed object)"),
    "positional": Limit(3, 4, "positional parameters of a function (more: keyword-only)"),
    "returns": Limit(4, 6, "return statements in a function"),
    "branches": Limit(8, 12, "branches in a function"),
    "nested_callbacks": Limit(2, 3, "callbacks nested in each other"),
    "file_lines": Limit(300, 500, "lines of code in a file"),
    "component_lines": Limit(120, 150, "lines of code in a React component"),
    "jsx_depth": Limit(6, 6, "JSX elements nested in a component"),
    "hooks": Limit(6, 10, "hooks in a React component (more: a custom hook that owns that state)"),
    "public_methods": Limit(10, 20, "public methods of a class"),
    "locals": Limit(10, 15, "local variables in a function"),
    "css_nesting": Limit(2, 3, "nested CSS rules"),
    "css_compound": Limit(3, 4, "compound selectors in one CSS selector"),
    "css_specificity": Limit(3, 4, "classes, attributes and pseudo-classes in one CSS selector (an id never)"),
}
ON_TOUCH = ("simpler", "strict")
KEYS = {"limits", "on_touch", "steps"}
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class LimitsError(ValueError):
    """A limit is looser than crissp's or not a limit at all; the message says which and why."""


def _whole(name: str, value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise LimitsError(f"{name} must be a whole number of at least 1")
    return value


def _tightened(name: str, value, where: str) -> Limit:
    """crissp's limit with the project's stricter hard limit; the target never above it."""
    own = CRISSP[name]
    hard = _whole(name, value)
    if hard > own.hard:
        raise LimitsError(
            f"{where} {hard} is looser than crissp's {own.hard}: a project may only make a limit stricter"
        )
    return Limit(min(own.target, hard), hard, own.what)


def _block(block) -> dict:
    if block is None:
        return {}
    if not isinstance(block, dict):
        raise LimitsError("complexity must be an object")
    unknown = sorted(set(block) - KEYS)
    if unknown:
        raise LimitsError(f"unknown field(s) {', '.join(unknown)}")
    return block


def _own(block: dict) -> dict:
    own = block.get("limits", {})
    if not isinstance(own, dict):
        raise LimitsError("limits must be an object")
    unknown = sorted(set(own) - set(CRISSP))
    if unknown:
        raise LimitsError(f"unknown limit {', '.join(unknown)}")
    return own


def _on_touch(value) -> str:
    if value not in ON_TOUCH:
        raise LimitsError(f"on_touch must be {' or '.join(ON_TOUCH)}")
    return value


STEP_FLOOR = max(CRISSP["ccn"].hard, CRISSP["cognitive"].hard)  # a ceiling at the limits is the last step


def _date(value, where: str) -> str:
    if isinstance(value, str) and DATE.fullmatch(value):
        try:
            return datetime.date.fromisoformat(value).isoformat()
        except ValueError:
            pass  # a day the calendar does not have: said below
    raise LimitsError(f"{where}.by must be a date, YYYY-MM-DD")


def _step(value, where: str) -> dict:
    if not isinstance(value, dict) or set(value) != {"ceiling", "by"}:
        raise LimitsError(f'{where} must be {{ceiling, by}}, like {{"ceiling": 50, "by": "2027-03-01"}}')
    ceiling = _whole(f"{where}.ceiling", value["ceiling"])
    if ceiling < STEP_FLOOR:
        raise LimitsError(
            f"{where}.ceiling {ceiling} is under the limits ({STEP_FLOOR}): make a limit stricter instead"
        )
    return {"ceiling": ceiling, "by": _date(value["by"], where)}


def steps(value) -> list[dict]:
    """E11-F6-02: the deadlines, in the order they come due."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise LimitsError('steps must be a list of {ceiling, by}, like [{"ceiling": 50, "by": "2027-03-01"}]')
    return sorted((_step(v, f"steps[{n}]") for n, v in enumerate(value)), key=lambda s: (s["by"], s["ceiling"]))


def passed(found: list[dict], today: str) -> dict | None:
    """The strictest step whose date has passed (due on its day, red after it), or None."""
    return min((s for s in found if s["by"] < today), key=lambda s: s["ceiling"], default=None)


def next_step(found: list[dict], today: str) -> dict | None:
    """The next step to come due, or None."""
    return next((s for s in found if s["by"] >= today), None)


def tightened(before: list[dict], after: list[dict]) -> bool:
    """Every step before is still held by one after: a ceiling as low or lower, by a date as early or earlier."""
    return all(any(a["ceiling"] <= b["ceiling"] and a["by"] <= b["by"] for a in after) for b in before)


def step_text(step: dict) -> str:
    return f"nothing above {step['ceiling']} by {step['by']}"


def parse(block, legacy_ccn=None) -> dict:
    """The limits that hold: crissp's, made stricter by the project's suites.json `complexity` block (and the older
    audit.quality.complexity); raises LimitsError on a looser or a wrong value."""
    block = _block(block)
    held = dict(CRISSP)
    if legacy_ccn is not None:
        held["ccn"] = _tightened("ccn", legacy_ccn, "audit.quality.complexity")
    for name, value in _own(block).items():
        tighter = _tightened(name, value, name)
        held[name] = tighter if tighter.hard <= held[name].hard else held[name]
    return {
        "limits": held,
        "on_touch": _on_touch(block.get("on_touch", "simpler")),
        "steps": steps(block.get("steps")),
    }


def readable_code() -> str:
    """E11-F4-01: the limits from the one table (CRISSP), and how code stays within them the first time."""
    hard = {name: limit.hard for name, limit in CRISSP.items()}
    return (
        f"Readable code: a function at most complexity {hard['ccn']}, cognitive complexity {hard['cognitive']}, "
        f"{hard['nloc']} lines, nesting {hard['nesting']}, {hard['params']} parameters (more: one typed object); a "
        f"file at most {hard['file_lines']} lines, a React component one job and at most {hard['component_lines']} "
        "lines (suites.json `complexity` may only be stricter). Name the design first (each unit, its layer, its "
        "tests), then test first; guard clauses, a table instead of an if/else chain; a function you touch leaves "
        "simpler. The commit hook refuses what breaks them; never a disable comment, noqa or raised limit."
    )


def hard(conf: dict, name: str) -> int:
    return conf["limits"][name].hard


def as_json(conf: dict) -> dict:
    held = {k: v._asdict() for k, v in conf["limits"].items()}
    return {"limits": held, "on_touch": conf["on_touch"], "steps": conf["steps"]}


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import project  # here, not at the top: project.py reads its limits from this module

    try:
        conf = project.load(project.root())
    except project.ConfigError as e:
        print(e, file=sys.stderr)
        return 2
    print(json.dumps(as_json(conf["complexity"]), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
