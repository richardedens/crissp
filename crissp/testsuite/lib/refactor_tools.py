"""The refactor tools (E11-F10): what an agent calls while it splits a knot, one module each, so each is built and
tested apart. The crissp tool (crissp/tool/server.py) offers what this registry loads; nothing else names them.

    NAMES                              the tools' modules, in the order they are offered: lib/refactor_<name>.py
    UNIT                               the input schema of a tool about one function, component or hook
    loaded(lib)                        {name: module} of those that are there (one not built yet is left out)
    tools(modules)                     their MCP schemas, in order
    answer(modules, root, tool, args)  the answer of the module that offers the tool
    handlers(modules)                  {tool: handler(root, args)} for the crissp tool's HANDLERS

A tool's module has TOOLS (its MCP schemas: name, description, inputSchema; one module may offer more than one) and
answer(root, tool, args) -> str, which raises ValueError for a wrong question and LookupError for what is missing
(Node.js, the kit, a report). It never prints on stdout: that is the crissp tool's MCP channel. A TypeScript side runs
through lib/refactor_node.py. Standard library only.
"""

import importlib.util
import sys
import types
from collections.abc import Callable
from pathlib import Path

LIB = Path(__file__).resolve().parent
sys.path.insert(0, str(LIB))  # a tool's module imports its neighbours (limits, refactor_node) by name

NAMES = ("score", "covered", "uses", "pin", "split", "move", "check")
UNIT = {  # the input of a tool about one function, component or hook
    "type": "object",
    "properties": {
        "file": {"type": "string", "description": "the file, from the project's folder"},
        "name": {"type": "string", "description": "the function, component or hook in it"},
    },
    "required": ["file", "name"],
    "additionalProperties": False,
}


def _load(path: Path, name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(f"crissp_refactor_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def loaded(lib: Path = LIB) -> dict[str, types.ModuleType]:
    return {name: _load(path, name) for name in NAMES if (path := Path(lib) / f"refactor_{name}.py").is_file()}


def tools(modules: dict[str, types.ModuleType]) -> list[dict]:
    return [tool for module in modules.values() for tool in module.TOOLS]


def answer(modules: dict[str, types.ModuleType], root: Path, tool: str, args: dict) -> str:
    offering = {t["name"]: module for module in modules.values() for t in module.TOOLS}
    if tool not in offering:
        raise ValueError(f"unknown tool {tool}")
    return offering[tool].answer(root, tool, args)


def _handler(modules: dict[str, types.ModuleType], tool: str) -> Callable[[Path, dict], str]:
    return lambda root, args: answer(modules, root, tool, args)


def handlers(modules: dict[str, types.ModuleType]) -> dict[str, Callable[[Path, dict], str]]:
    return {tool["name"]: _handler(modules, tool["name"]) for tool in tools(modules)}
