"""No vague red (F-178): every failing step says one next action, and after two failed tries it says to stop.

    action(step, log)          the one next thing to do, read from the step's log: the first failing test, the first
                               file:line a tool names (ruff, ESLint, the gate's uncovered line, a scan's finding), the function
                               the quality ratchet names, else
                               "stop and ask the product owner"
    strike(results, step, ok)  how many times in a row the step failed (results/strikes.json; a pass clears it)

An agent that is told "red" tries anything that turns it green; an agent that is told where tries that place. Two
failed tries on one step mean the next try is a guess: then the run says to stop and ask, and never to loosen a gate.
Standard library only.
"""

import json
import re
from pathlib import Path

STRIKES = "strikes.json"
STOP_AFTER = 2
_TEST = re.compile(r"^FAILED (\S+?)::(\S+)", re.MULTILINE)
_UNCOVERED = re.compile(r"✗ (\S+:\d+): (changed line not covered|.*not covered.*)$", re.MULTILINE)
_AT = re.compile(r"^\s*(?:-\s+)?([\w./-]+\.\w+):(\d+)(?::\d+)?:?\s+(.+)$", re.MULTILINE)
_WORSE = re.compile(r"^REGRESSION (([\w./-]+)::(\S+) .+)$", re.MULTILINE)  # the quality ratchet
_HELD = re.compile(r"^\s+(?:-|✗) (.+)$", re.MULTILINE)  # what the hook, the check and the audit hold, one per line
FIX = "fix the code, never the test, the lint or the gate's settings"
ASK = "stop and ask the product owner: crissp found no one place to fix"


def action(key: str, log: str) -> str:
    """The one next action for a failed step, from its log."""
    test = _TEST.search(log)
    if test:
        return f"make {test.group(2)} in {test.group(1)} pass: {FIX} (results/{key}.log says why)"
    uncovered = _UNCOVERED.search(log)
    if uncovered:
        return f"cover {uncovered.group(1)} with a test of what it does (a pragma does not count)"
    worse = _WORSE.search(log)
    if worse:
        return (
            f"simplify {worse.group(3)} in {worse.group(2)} (split it, remove the copy): {worse.group(1).strip()[:160]}; "
            "never accept the numbers to get green"
        )
    at = _AT.search(log)
    if at:
        return f"{at.group(1)}:{at.group(2)}: {at.group(3).strip()[:160]}: {FIX}"
    held = _HELD.search(log)
    if held:
        return f"{held.group(1).strip()[:200]}"
    return f"{ASK} (results/{key}.log)"


def strike(results: Path, key: str, ok: bool) -> int:
    """The step's failures in a row, this one counted; a pass clears them."""
    path = Path(results) / STRIKES
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    count = 0 if ok else int(data.get(key, 0) if isinstance(data.get(key, 0), int) else 0) + 1
    data[key] = count
    path.write_text(json.dumps(data, indent=1) + "\n")
    return count


def said(key: str, log: str, count: int) -> list[str]:
    """What the run prints under a failed step."""
    lines = [f"  Next: {action(key, log)}"]
    if count >= STOP_AFTER:
        lines.append(
            f"  !! {key} failed {count} times in a row: stop, and ask the product owner. Do not loosen a test, a "
            "lint or a gate to get it green: crissp holds that until they approve it."
        )
    return lines
