"""The refactor tool split (E11-F10-06): where a function or component that is over the limits divides by
responsibility, before it is split. Nothing is written.

    proposal(root, file, name)   the facts: {"unit", "groups": [{kind, name, lines, inputs, outputs, score}], "rest",
                                 "one"}; kind is hook, component, helper or api; lines [start, end] or a list of
                                 them; one is why it stays one, or None
    held(root)                   the limits a score is held to: crissp's, or the project's stricter suites.json ones
    answer(root, tool, args)     the proposal as a short text for an agent's context

The statements are grouped by what they share (frontend-lint/refactor/split.mjs, with the kit's TypeScript): the state,
refs and values one declares and another reads. A group that would only hand its values on is no split (never
part1/part2): then the answer says it stays one, and why. TypeScript and JavaScript first; Python comes with E11-F10-10.
Standard library only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project
import refactor_node

FRONTEND = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
TOOLS = [
    {
        "name": "split",
        "description": (
            "When a function or component is over the limits: where it divides by responsibility, before splitting "
            "it. Groups its statements by the state, props and values they share into a custom hook, a sub-component, "
            "a pure helper or an API call, each named, with its inputs, outputs and estimated score against the "
            "limits, and what is left; or says why it stays one. TypeScript and JavaScript (.ts .tsx .js .jsx .mjs "
            ".cjs). Writes nothing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "the file, from the project's folder"},
                "name": {"type": "string", "description": "the function, component or hook in it"},
            },
            "required": ["file", "name"],
            "additionalProperties": False,
        },
    }
]
ADVICE = {
    "hook": "a custom hook owns the state with its effects and handlers (FE-STATE-002)",
    "api": "the API layer: a client function or a query hook (FE-STATE-001)",
    "helper": "a pure function, tested without stand-ins",
    "component": "a sub-component with these props (FE-CMP-003)",
}
MEASURES = {"ccn": "complexity", "cognitive": "cognitive"}  # a limit → the score it holds


def _source(root: Path, file: str) -> None:
    suffix = Path(file).suffix
    if suffix == ".py":
        raise ValueError("split reads TypeScript and JavaScript for now; Python comes with E11-F10-10")
    if suffix not in FRONTEND:
        raise ValueError(f"split reads {', '.join(FRONTEND)}: not {file}")
    path = (root / file).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"{file} is not in the project")
    if not path.is_file():
        raise LookupError(f"no file {file} in the project")


def proposal(root: Path, file: str, name: str, tools: refactor_node.Tools = refactor_node.REAL) -> dict:
    _source(root, file)
    return refactor_node.ask(root, "split", {"file": file, "name": name}, tools)


def held(root: Path) -> dict[str, int]:
    try:
        conf = project.load(root)["complexity"]
    except project.ConfigError:
        conf = project.limits.parse(None)
    return {name: project.limits.hard(conf, name) for name in ("ccn", "cognitive", "nloc", "component_lines")}


def _measure(value: int, limit: int) -> str:
    return f"{value} (over {limit})" if value > limit else str(value)


def _score(score: dict, kind: str, limits: dict[str, int]) -> str:
    lines = limits["component_lines" if kind == "component" else "nloc"]
    shown = [f"{key} {_measure(score[key], limits[name])}" for name, key in MEASURES.items()]
    return ", ".join([*shown, f"lines {_measure(score['lines'], lines)}"])


def _lines(lines: list) -> str:
    """[start, end], or a list of them: 6-17, or 19-20, 22."""
    runs = lines if isinstance(lines[0], list) else [lines]
    return ", ".join(f"{a}-{b}" if a < b else str(a) for a, b in runs)


def _group(group: dict, limits: dict[str, int]) -> str:
    component = group["kind"] == "component"
    given = ", ".join(group["inputs"]) or "nothing"
    made = ", ".join(group["outputs"])
    flow = f"props {given}; renders {made}" if component else f"in {given}; out {made}"
    where = _lines(group["lines"])
    return f"- {group['kind']} {group['name']} ({where}): {flow}; {_score(group['score'], group['kind'], limits)}"


def text(found: dict, file: str, limits: dict[str, int]) -> str:
    unit, groups = found["unit"], found["groups"]
    head = (
        f"split {unit['name']} ({unit['kind']}, {file} {_lines(unit['lines'])}): "
        f"{_score(unit['score'], unit['kind'], limits)}; "
    )
    if found["one"]:
        return head + f"it stays one: {found['one']}"
    kinds = dict.fromkeys(g["kind"] for g in groups)
    return "\n".join(
        [
            head + f"it divides by responsibility into {len(groups)}:",
            *(_group(g, limits) for g in groups),
            f"left in {unit['name']}: {_score(found['rest']['score'], unit['kind'], limits)}",
            "; ".join(f"{kind}: {ADVICE[kind]}" for kind in kinds),
            "Nothing was written: split it with these names, test first, each part within the limits.",
        ]
    )


def answer(root: Path, tool: str, args: dict, tools: refactor_node.Tools = refactor_node.REAL) -> str:
    file, name = args.get("file"), args.get("name")
    if not (isinstance(file, str) and isinstance(name, str) and file and name):
        raise ValueError("split needs file and name (a function, component or hook in that file)")
    return text(proposal(root, file, name, tools), file, held(root))
