"""score (E11-F10-02): how far one function, component or hook is from crissp's limits, now and at HEAD.

    answer(root, "score", {"file": f, "function": name?})   the scores as compact text, for an agent's context
    script(root, file)                                       the file as the project names it; ValueError when it is
                                                             no TypeScript or JavaScript file of the project
    head_text(root, rel)                                     its text at HEAD, None when it has none
    scored(root, rels, function, node)                       score.mjs's answer per file (frontend-lint/refactor)
    judged(unit, before, held)                               its rows: (measure, now, at HEAD, limit)
    over(rows)                                               the rows over their limit

The numbers come from the kit's ESLint with crissp's config (frontend-lint/refactor/scores.mjs); the limits are the
project's (lib/baseline_limits.py: crissp's, or its suites.json's stricter ones). A component's lines are held to the
component limit, every other function's to the function limit. Python comes with E11-F10-10. Standard library only.
"""

import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline_limits
import refactor_node
import touch

SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
MEASURES = {  # what score.mjs measures → its limit in lib/limits.py, and how a person reads it
    "ccn": ("ccn", "complexity"),
    "cognitive": ("cognitive", "cognitive"),
    "nloc": ("nloc", "lines"),
    "nesting": ("nesting", "nesting"),
    "params": ("params", "parameters"),
    "jsx_depth": ("jsx_depth", "JSX depth"),
    "statements": ("statements", "statements"),
}
TOOLS = [
    {
        "name": "score",
        "description": (
            "How far a TypeScript or JavaScript function, component or hook is from crissp's limits: complexity, "
            "cognitive complexity, lines, nesting, parameters, JSX depth and statements, each with its limit, now "
            "and at HEAD. Call it before you split a function, and after every edit of a function over the limits, "
            "to see the numbers move. Without function: every one in the file, worst first."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "the file, from the project's folder"},
                "function": {"type": "string", "description": "the function, component or hook (default: all)"},
            },
            "required": ["file"],
            "additionalProperties": False,
        },
    }
]


class Row(NamedTuple):
    """One measure of a function: now (None: not measured in this kind of file), at HEAD (None: new), its limit."""

    label: str
    now: int | None
    head: int | None
    limit: int


def script(root: Path, file) -> str:
    if not isinstance(file, str) or not file:
        raise ValueError("score needs a file: its path from the project's folder")
    path = (root / file).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"{file} is outside the project")
    if path.suffix == ".py":
        raise ValueError("Python comes with E11-F10-10; the refactor tools answer for TypeScript and JavaScript now")
    if path.suffix not in SUFFIXES:
        raise ValueError(f"score answers for {', '.join(SUFFIXES)}, not {file}")
    if not path.is_file():
        raise ValueError(f"no file {file}")
    return path.relative_to(root.resolve()).as_posix()


def head_text(root: Path, rel: str) -> str | None:
    done = subprocess.run(["git", "show", f"HEAD:./{rel}"], cwd=root, capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else None


def scored(root: Path, rels: list[str], function: str | None, node: refactor_node.Tools) -> list[dict]:
    request = {"files": [{"file": rel, "head": head_text(root, rel)} for rel in rels], "function": function}
    return refactor_node.ask(root, "score", request, node)["files"]


def _limit(unit: dict, measure: str, held: dict[str, int]) -> int:
    if measure == "nloc" and unit["kind"] == "component":
        return held["component_lines"]
    return held[MEASURES[measure][0]]


def judged(unit: dict, before: dict | None, held: dict[str, int]) -> list[Row]:
    then = before["measures"] if before else {}
    return [Row(label, unit["measures"][m], then.get(m), _limit(unit, m, held)) for m, (_, label) in MEASURES.items()]


def over(rows: list[Row]) -> list[Row]:
    return [r for r in rows if r.now is not None and r.now > r.limit]


def _flag(row: Row) -> str:
    said = ["over"] if over([row]) else []
    if row.now is not None and row.head is not None and row.now != row.head:
        said.append(f"{'up' if row.now > row.head else 'down'} {abs(row.now - row.head)}")
    return ", ".join(said)


def _row(row: Row) -> str:
    if row.now is None:
        return f"  {row.label:<12}{'-':>6}  not measured here"
    then = "new" if row.head is None else f"HEAD {row.head}"
    return f"  {row.label:<12}{row.now:>6}  {then:<10} limit {row.limit:<5} {_flag(row)}".rstrip()


def _since(before: dict | None, head: list | None) -> str:
    if head is None:
        return "; a new file, no HEAD side"
    return "" if before else "; new since HEAD"


def _state(rows: list[Row]) -> str:
    high = over(rows)
    return f"over the limits on {', '.join(r.label for r in high)}" if high else "within the limits"


def _table(rel: str, pair: tuple[dict, dict | None], head: list | None, held: dict) -> str:
    unit, before = pair
    rows = judged(unit, before, held)
    where = f"{unit['name']} ({unit['kind']}, {rel}:{unit['line']}-{unit['end']})"
    return "\n".join([f"{where}: {_state(rows)}{_since(before, head)}", *map(_row, rows)])


def _over_said(row: Row) -> str:
    then = "" if row.head is None else f" (HEAD {row.head})"
    return f"{row.label} {row.now} > {row.limit}{then}"


def _summary(pair: tuple[dict, dict | None], head: list | None, held: dict) -> str:
    unit, before = pair
    high = over(judged(unit, before, held))
    since = "" if head is None else _since(before, head)  # a new file is said once, above
    said = f"over: {', '.join(map(_over_said, high))}" if high else f"within the limits{since}"
    return f"- {unit['name']} ({unit['kind']}, {unit['line']}-{unit['end']}): {said}"


def _worst(pair: tuple[dict, dict | None], held: dict) -> tuple[int, float]:
    rows = [r for r in judged(pair[0], pair[1], held) if r.now is not None]
    return len(over(rows)), max(r.now / r.limit for r in rows)


def pairs(scores: dict) -> list[tuple[dict, dict | None]]:
    """Each unit now with itself at HEAD (by name; the second of a name is name#2), or None."""
    before = touch.keyed(scores["head"] or [])
    return [(unit, before.get(key)) for key, unit in touch.keyed(scores["now"]).items()]


def _file(rel: str, scores: dict, held: dict) -> str:
    found = sorted(pairs(scores), key=lambda p: _worst(p, held), reverse=True)
    if not found:
        return f"score {rel}: no functions, components or hooks"
    high = sum(1 for p in found if _worst(p, held)[0])
    new = _since(None, None) if scores["head"] is None else ""
    said = (
        f"score {rel}: {len(found)} functions, {high} over the limits{new}, worst first (name one for all its measures)"
    )
    return "\n".join([said, *(_summary(p, scores["head"], held) for p in found)])


def answer(root: Path, tool: str, args: dict, node: refactor_node.Tools = refactor_node.REAL) -> str:
    rel = script(root, args.get("file"))
    function = args.get("function")
    if function is not None and not isinstance(function, str):
        raise ValueError("function must be a name")
    (scores,) = scored(root, [rel], function, node)
    held = baseline_limits.held(root)
    if function is None:
        return _file(rel, scores, held)
    return "\n\n".join(_table(rel, p, scores["head"], held) for p in pairs(scores))
