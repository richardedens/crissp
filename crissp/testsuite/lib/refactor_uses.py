"""The refactor tool uses (E11-F10-04): every place a component, hook or function is used, through the TypeScript
compiler over its project (frontend-lint/refactor/uses.mjs: aliases, barrels, renamed, default, namespace and lazy
imports followed), with the props or arguments each passes, the props no caller passes, and the unit's own imports,
hooks and API calls. Frontend first; Python comes with E11-F10-10.

    facts(root, file, name)    the facts as a dict, for the pin tool (E11-F10-05): uses [{file, line, via, how,
                               passes}], unpassed, imports, hooks, api [{call, line}], importers [{file, line, via}],
                               props, kind, file (from the project's folder)
    answer(root, tool, args)   the facts as compact text, for an agent's context

ValueError for a wrong question (no file, a file outside the project, a kind it does not read yet, a name that is not
there); LookupError when Node.js or the kit is missing. Never prints on stdout. Standard library only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refactor_node

FRONTEND = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
LISTS = ("uses", "unpassed", "imports", "hooks", "api", "importers", "props")
MOST_USES = 15  # uses listed at most, and within USES_TEXT characters
USES_TEXT = 900
MOST_PROPS = 5  # props or arguments per use
MOST_LISTED = 10  # imports, hooks, API calls
MOST_IMPORTERS = 6
VALUE = 24  # characters of a passed value

TOOLS = [
    {
        "name": "uses",
        "description": (
            "Call before splitting, moving or changing the props of a component: every caller and what it passes. "
            "uses(file, name) finds, with the TypeScript compiler over the whole project, every place a component, "
            "hook or function is used (file, line, through which import: barrels, renamed, default and lazy imports "
            "followed), the props or arguments each passes (a spread as such), the props no caller passes, and the "
            "unit's own imports, hooks and API calls. TypeScript and JavaScript (.ts .tsx .js .jsx .mjs .cjs)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {"type": "string", "description": "the file that declares it, from the project's folder"},
                "name": {"type": "string", "description": "the component, hook or function"},
            },
            "required": ["file", "name"],
            "additionalProperties": False,
        },
    }
]


def _question(args: dict) -> tuple[str, str]:
    file, name = args.get("file"), args.get("name")
    if not (isinstance(file, str) and file and isinstance(name, str) and name):
        raise ValueError("uses needs file and name: the file that declares it, and the component, hook or function")
    return file, name


def _relative(root: Path, file: str) -> str:
    """The file from the project's folder, after the questions it can be refused for."""
    suffix = Path(file).suffix
    if suffix == ".py":
        raise ValueError(f"{file}: Python comes with E11-F10-10; uses reads TypeScript and JavaScript now")
    if suffix not in FRONTEND:
        raise ValueError(f"{file}: uses reads .ts, .tsx, .js, .jsx, .mjs and .cjs")
    path = (root / file).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError(f"{file} is outside the project")
    if not path.is_file():
        raise ValueError(f"no file {file} in the project")
    return path.relative_to(root.resolve()).as_posix()


def facts(root: Path, file: str, name: str) -> dict:
    relative = _relative(root, file)
    found = refactor_node.ask(root, "uses", {"file": relative, "name": name})
    return {key: found.get(key, []) for key in LISTS} | {"kind": found.get("kind", "function"), "file": relative}


def _more(items: list[str], most: int, sep: str = ", ") -> str:
    shown = sep.join(items[:most]) or "none"
    return f"{shown} +{len(items) - most} more" if len(items) > most else shown


def _clip(text: str, most: int = VALUE) -> str:
    return text if len(text) <= most else text[: most - 1] + "…"


def _passes(use: dict) -> str:
    said = [
        f"{key} {value}" if key.startswith("...") else f"{key}={_clip(value)}" for key, value in use["passes"].items()
    ]
    if said:
        return _more(said, MOST_PROPS)
    return {"jsx": "no props", "call": "no arguments"}.get(use["how"], "as a value, not called")


def _uses(uses: list[dict]) -> list[str]:
    lines: list[str] = []
    for use in uses[:MOST_USES]:
        line = f"{use['file']}:{use['line']} via {_clip(use['via'], 60)}: {_passes(use)}"
        if lines and sum(map(len, lines)) + len(line) > USES_TEXT:
            break
        lines.append(line)
    if len(uses) > len(lines):
        lines.append(f"… and {len(uses) - len(lines)} more uses")
    return lines


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _head(name: str, found: dict) -> str:
    unit = f"{name} ({found['kind']}, {found['file']})"
    uses = found["uses"]
    if not uses:
        return f"{unit} is used nowhere in the project"
    files = len({use["file"] for use in uses})
    return f"{unit}: {_count(len(uses), 'use')} in {_count(files, 'file')}"


def _unpassed(found: dict) -> list[str]:
    if not (found["uses"] and found["unpassed"]):
        return []
    what = "props no caller passes" if found["kind"] == "component" else "parameters no call passes"
    return [f"{what}: {', '.join(found['unpassed'])}"]


def _own(found: dict) -> list[str]:
    calls = [f"{api['call']} (line {api['line']})" for api in found["api"]]
    return [
        f"its imports: {_more(found['imports'], MOST_LISTED)}",
        f"its hooks: {_more(found['hooks'], MOST_LISTED)}",
        f"its API calls: {_more(calls, MOST_LISTED, '; ')}",
    ]


def text(name: str, found: dict) -> str:
    lines = [_head(name, found), *_uses(found["uses"])]
    came = {(use["file"], use["via"]) for use in found["uses"]}
    importers = [f"{i['file']}:{i['line']} {i['via']}" for i in found["importers"] if (i["file"], i["via"]) not in came]
    if importers:
        lines.append(f"imported or re-exported: {_more(importers, MOST_IMPORTERS, '; ')}")
    return "\n".join([*lines, *_unpassed(found), *_own(found)])


def answer(root: Path, tool: str, args: dict) -> str:
    file, name = _question(args)
    return text(name, facts(root, file, name))
