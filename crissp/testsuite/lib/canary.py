"""Canaries for the complexity checks (E11-F3-02): each proves, at run time, that it still catches what it must.

A complexity check that silently stopped working (lizard reading nothing, a parser that changed, a pattern that no
longer matches) looks exactly like clean code. So before a check judges, it is shown a case planted at run time:

- KNOTS: a Python and a TypeScript function of cyclomatic complexity 20 (and cognitive 19), measured in the same
  lizard run as the code (lib/touch.py) or next to it (lib/quality.py); missed() says what was not caught;
- unproven(): the cognitive measure (lib/cognitive.py) on the Python knot, and the suppression hunt (lib/gatekeep.py)
  on each marker that silences a complexity rule.

A canary not caught is a problem: the check is red, never green by being blind. Standard library only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cognitive
import gatekeep

BRANCHES = 19  # one function, 19 ifs: cyclomatic complexity 20, cognitive complexity 19
KNOTS = {
    "crissp-canary/knot.py": "def knot(a):\n"
    + "".join(f"    if a == {n}:\n        a += 1\n" for n in range(BRANCHES))
    + "    return a\n",
    "crissp-canary/knot.ts": "export function knot(a: number): number {\n"
    + "".join(f"  if (a === {n}) {{\n    a += 1;\n  }}\n" for n in range(BRANCHES))
    + "  return a;\n}\n",
}
LANGUAGE = {".py": "Python", ".ts": "TypeScript"}
MARKERS = (  # what would silence a complexity rule: the hunt must find each (two are put together, so that this
    # file itself holds no such comment for the hunt or lizard to read)
    "# no" + "qa: C901",
    "// eslint-disable-next-line complexity",
    '/* eslint complexity: ["error", 99] */',
    "# lizard " + "forgives",
    "/* stylelint-disable max-nesting-depth */",
)


def missed(found: dict[str, list[dict]]) -> list[str]:
    """The planted knots the measure did not see at their complexity (found: path → its functions)."""
    return [
        f"canary not caught: a planted {LANGUAGE[Path(path).suffix]} function of cyclomatic complexity "
        f"{BRANCHES + 1} was not measured as such, so the complexity check does not work"
        for path in KNOTS
        if not any(f["ccn"] >= BRANCHES + 1 for f in found.get(path, []))
    ]


def _cognitive() -> list[str]:
    score = max((f["cognitive"] for f in cognitive.functions(KNOTS["crissp-canary/knot.py"])), default=0)
    if score >= BRANCHES:
        return []
    return [
        f"canary not caught: a planted Python function of cognitive complexity {BRANCHES} was measured at {score}, "
        "so the cognitive complexity check does not work"
    ]


def unproven() -> list[str]:
    """The cognitive measure and the suppression hunt, each on its canary."""
    hunted = [
        f"canary not caught: the suppression hunt did not find {marker}"
        for marker in MARKERS
        if not gatekeep.added_suppressions(b"", marker.encode())
    ]
    return [*_cognitive(), *hunted]
