"""The refactor tools move and extract (E11-F10-07): a file moved, or a top-level function, component, hook or type
taken out into a new or existing file, with every import of it rewritten by TypeScript's language service
(frontend-lint/refactor/move.mjs and extract.mjs, through lib/refactor_node.py). A dry run by default; with write: true
the edits are written, all or nothing, and never when one would land outside the project or in crissp's or the
product owner's files (lib/guards.py), or when the result type-checks worse than before.

    TOOLS                          the MCP schemas of move and extract
    answer(root, tool, args)       the edits, compact, and with write: true what was written (or why nothing was)
    question(root, tool, args)     the question checked: frontend files in the project, a name to extract
    said(tool, asked, found)       the compact answer: per file its changed lines, old → new
    refusal(root, found)           why nothing may be written, or ""
    written(root, found)           the texts written and the moved file removed; nothing when a write fails

Frontend files only (.ts, .tsx, .js, .jsx, .mjs, .cjs); Python comes with E11-F10-10. Never prints on stdout (the
crissp tool's MCP channel). Standard library only.
"""

import os
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import guards
import refactor_node

SUFFIXES = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
PYTHON = "a .py file: Python comes with E11-F10-10; move and extract take TypeScript and JavaScript for now"
FIELDS = {"move": ("file", "to"), "extract": ("file", "name", "to")}
NAME = re.compile(r"^[A-Za-z_$][\w$]*$")
BUDGET = 1800  # characters: the answer stays under about 2,000
HUNKS = 3  # changes shown per file
SIDE = 70  # characters of each side of a change
WORSE = 5  # new type errors shown
DRY = "A dry run: nothing is written; write: true applies it (when it type-checks no worse than before)."
WHEN = "instead of editing imports by hand; a dry run first (the edits), write: true applies them all or none."

_PATH = {"type": "string", "description": "a path from the project's folder"}
_WRITE = {"type": "boolean", "description": "apply the edits (default false: a dry run)"}
TOOLS = [
    {
        "name": "move",
        "description": (
            "Call this to move a file (TypeScript or JavaScript) and rewrite every import of it, re-exports, barrels "
            f"and tsconfig path aliases too, {WHEN}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"file": _PATH, "to": _PATH | {"description": "the new path"}, "write": _WRITE},
            "required": ["file", "to"],
            "additionalProperties": False,
        },
    },
    {
        "name": "extract",
        "description": (
            "Call this to take a top-level function, component, hook or type out into its own (new or existing) "
            f"file, with the imports it needs, imported again wherever it was used, {WHEN}"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": _PATH,
                "name": {"type": "string", "description": "the top-level name to take out"},
                "to": _PATH | {"description": "the file it goes into"},
                "write": _WRITE,
            },
            "required": ["file", "name", "to"],
            "additionalProperties": False,
        },
    },
]


# --- the question ---


def _path(root: Path, args: dict, key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{key}: a path in the project")
    suffix = Path(value).suffix
    if suffix == ".py":
        raise ValueError(f"{key}: {PYTHON}")
    if suffix not in SUFFIXES:
        raise ValueError(f"{key}: {value} is no frontend file ({', '.join(SUFFIXES)})")
    rel = guards.relative(value, root)
    if rel is None or rel.startswith(".."):
        raise ValueError(f"{key}: {value} is outside the project")
    return rel


def _name(args: dict) -> str:
    name = args.get("name")
    if not isinstance(name, str) or not NAME.match(name):
        raise ValueError("name: the name of a top-level function, component, hook or type")
    return name


def _write(tool: str, args: dict) -> bool:
    unknown = sorted(set(args) - {*FIELDS[tool], "write"})
    if unknown:
        raise ValueError(f"{tool} takes {', '.join(FIELDS[tool])} and write; not {', '.join(unknown)}")
    write = args.get("write", False)
    if not isinstance(write, bool):
        raise ValueError("write: true or false")
    return write


def question(root: Path, tool: str, args: dict) -> dict:
    asked = {"file": _path(root, args, "file"), "to": _path(root, args, "to")}
    if tool == "extract":
        asked["name"] = _name(args)
    if not (root / asked["file"]).is_file():
        raise LookupError(f"{asked['file']} is not there")
    if asked["file"] == asked["to"]:
        raise ValueError("to is the file itself")
    if tool == "move" and (root / asked["to"]).exists():
        raise ValueError(f"{asked['to']} is already there: a move never overwrites a file")
    return asked


# --- the answer ---


def _side(text: str) -> str:
    one = " ⏎ ".join(line.strip() for line in text.splitlines() if line.strip()) or "(nothing)"
    return one if len(one) <= SIDE else one[: SIDE - 1] + "…"


def _header(edit: dict) -> str:
    if edit.get("from"):
        return f"{edit['file']} (moved from {edit['from']})"
    return f"{edit['file']} (new)" if edit.get("created") else edit["file"]


def _file(edit: dict) -> str:
    hunks = edit.get("hunks", [])
    shown = [f"  {h['line']}: {_side(h['old'])} → {_side(h['new'])}" for h in hunks[:HUNKS]]
    if len(hunks) > HUNKS:
        shown.append(f"  … {len(hunks) - HUNKS} more changes")
    return "\n".join([_header(edit), *shown])


def said(tool: str, asked: dict, found: dict) -> str:
    edits = found.get("edits", [])
    what = f"{asked['name']} from {asked['file']}" if tool == "extract" else asked["file"]
    lines = [f"{tool} {what} → {asked['to']}: {len(edits)} files change"]
    for at, edit in enumerate(edits):
        block = _file(edit)
        if sum(map(len, lines)) + len(block) > BUDGET:
            rest = edits[at:]
            lines.append(f"… and {len(rest)} more files ({sum(len(e.get('hunks', [])) for e in rest)} changes)")
            break
        lines.append(block)
    return "\n".join(lines)


# --- the write ---


def _targets(found: dict) -> list[str]:
    return [f["file"] for f in found.get("files", [])] + list(found.get("gone", []))


def _misplaced(root: Path, found: dict) -> str:
    targets = [(file, guards.relative(file, root)) for file in _targets(found)]
    outside = [file for file, rel in targets if rel is None or rel.startswith("..")]
    if outside:
        return f"{', '.join(outside)} would be outside the project"
    owned = [rel for _, rel in targets if guards.protected(rel)]
    return f"{', '.join(owned)} is crissp's or the product owner's: a refactor tool never writes it" if owned else ""


def _worse(found: dict) -> str:
    worse = found.get("worse") or []
    if not worse:
        return ""
    more = f"\n  … {len(worse) - WORSE} more" if len(worse) > WORSE else ""
    return "the result type-checks worse than before:\n  " + "\n  ".join(worse[:WORSE]) + more


def refusal(root: Path, found: dict) -> str:
    return _misplaced(root, found) or _worse(found)


def _stage(root: Path, files: list[dict]) -> list[tuple[Path, Path]]:
    staged = []
    try:
        for f in files:
            path = root / f["file"]
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(f".{path.name}.crissp-{os.getpid()}")
            temp.write_text(f["text"], encoding="utf-8", newline="")
            staged.append((temp, path))
            if path.exists():
                shutil.copymode(path, temp)
    except OSError:
        for temp, _ in staged:
            temp.unlink(missing_ok=True)
        raise
    return staged


def written(root: Path, found: dict) -> int:
    staged = _stage(root, found.get("files", []))
    for temp, path in staged:
        os.replace(temp, path)
    for gone in found.get("gone", []):
        (root / gone).unlink(missing_ok=True)
    return len(staged)


def _applied(root: Path, found: dict) -> str:
    why = refusal(root, found)
    if why:
        return f"Nothing written: {why}"
    try:
        count = written(root, found)
    except OSError as e:
        return f"Nothing written: {e}"
    return f"Written: {count} files; it type-checks no worse than before."


def answer(root: Path, tool: str, args: dict, tools: refactor_node.Tools = refactor_node.REAL) -> str:
    if tool not in FIELDS:
        raise ValueError(f"unknown tool {tool}")
    root = Path(root)
    write = _write(tool, args)
    asked = question(root, tool, args)
    found = refactor_node.ask(root, tool, asked | {"check": write}, tools)
    text = said(tool, asked, found)
    return f"{text}\n{_applied(root, found) if write else DRY}"
