"""The refactor tool pin (E11-F10-05): before an agent changes code no test reaches, it proposes the characterization
test that holds what the code does now, from how its real callers use it (the uses tool's facts), and writes nothing.
TypeScript and React first: the proposal is made by frontend-lint/refactor/pin.mjs with the kit's TypeScript.

    TOOLS                       pin's MCP schema
    answer(root, tool, args)    the test's path, its code and a short list of what to check
    Deps                        where node runs (refactor_node.Tools) and how the uses tool is found; tests stand in

Without the uses tool the proposal comes from the declared props and parameters only, and says so. Standard library only;
nothing on stdout (the crissp tool's MCP channel).
"""

import sys
import types
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refactor_node
import refactor_tools

FRONTEND = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
FENCES = {".tsx": "tsx", ".ts": "ts", ".jsx": "jsx"}
BUDGET = 600  # characters of the answer besides the test's code
MORE = "more to check: run it and read what fails"

TOOLS = [
    {
        "name": "pin",
        "description": (
            "Call it when covered says no test reaches the code: before changing it, write this test and see it green. "
            "Proposes a characterization test of one function, component or hook (.ts, .tsx, .js, .jsx, .mjs, .cjs) "
            "that holds what it does now: rendered or called as its real callers do (the uses tool), queried by role, "
            "label and text, a mock for each handler, in the project's runner (vitest or jest) and folders. Writes "
            "nothing: answers the test's path, its code, and what to check (the values it could not infer)."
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


def _uses() -> types.ModuleType | None:
    return refactor_tools.loaded().get("uses")


@dataclass(frozen=True)
class Deps:
    tools: refactor_node.Tools = field(default_factory=refactor_node.Tools)
    uses: Callable[[], types.ModuleType | None] = _uses


def _question(root: Path, tool: str, args: dict) -> tuple[str, str]:
    if tool != "pin":
        raise ValueError(f"pin answers pin, not {tool}")
    file, name = args.get("file"), args.get("name")
    if not (isinstance(file, str) and file and isinstance(name, str) and name):
        raise ValueError("pin needs file and name: the file from the project's folder, the unit in it")
    suffix = Path(file).suffix
    if suffix == ".py":
        raise ValueError("pin covers TypeScript and JavaScript for now: Python comes with E11-F10-10")
    if suffix not in FRONTEND:
        raise ValueError(f"pin covers .ts, .tsx, .js, .jsx, .mjs or .cjs files, not {file}")
    at = (root / file).resolve()
    if not at.is_relative_to(root.resolve()):
        raise ValueError(f"{file} is not inside the project")
    if not at.is_file():
        raise LookupError(f"no file {file}")
    return file, name


def _checks(head: str, checks: list[str]) -> list[str]:
    """What to check, one line each, cut to the budget with how many more there are."""
    kept, left = [], BUDGET - len(head)
    for i, check in enumerate(checks):
        line = f"- {check}"
        reserve = 0 if i == len(checks) - 1 else len(MORE) + 8
        if len(line) + 1 + reserve > left:
            return [*kept, f"- and {len(checks) - i} {MORE}"]
        kept.append(line)
        left -= len(line) + 1
    return kept


def _said(name: str, proposal: dict) -> str:
    if not all(key in proposal for key in ("path", "code", "check")):
        raise LookupError("pin.mjs answered no proposal")
    at = proposal["path"]
    head = f"pin {name}: write this test at {at} and see it green before you change {name} (pin writes nothing)."
    fence = FENCES.get(Path(at).suffix, "js")
    checks = _checks(head, proposal["check"])
    return "\n".join([head, "", f"```{fence}", proposal["code"].rstrip("\n"), "```", "", "Check:", *checks])


REAL = Deps()


def answer(root: Path, tool: str, args: dict, deps: Deps = REAL) -> str:
    file, name = _question(root, tool, args)
    uses = deps.uses()
    callers = None if uses is None else uses.facts(root, file, name).get("uses", [])
    proposal = refactor_node.ask(root, "pin", {"file": file, "name": name, "uses": callers}, deps.tools)
    return _said(name, proposal)
