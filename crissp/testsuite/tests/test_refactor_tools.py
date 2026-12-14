"""E11-F10-01: the refactor tools are one module each (lib/refactor_<name>.py), loaded by the registry
(lib/refactor_tools.py) when they are there, and offered by the crissp tool with no other file changed."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_tools

MODULE = """
TOOLS = [{"name": "%(tool)s", "description": "d", "inputSchema": {"type": "object"}}]


def answer(root, tool, args):
    if args.get("wrong"):
        raise ValueError("a wrong question")
    return f"{tool} in {root.name}: {args}"
"""


def _lib(tmp_path: Path, **modules: str) -> Path:
    for name, tool in modules.items():
        (tmp_path / f"refactor_{name}.py").write_text(MODULE % {"tool": tool})
    return tmp_path


def test_the_modules_that_are_there_are_loaded_in_the_registrys_order(tmp_path):
    """covers: E11-F10-01/AC-1"""
    lib = _lib(tmp_path, split="split", score="score")
    loaded = refactor_tools.loaded(lib)
    assert list(loaded) == ["score", "split"]
    assert [t["name"] for t in refactor_tools.tools(loaded)] == ["score", "split"]


def test_no_module_built_yet_offers_nothing(tmp_path):
    """covers: E11-F10-01/AC-1"""
    assert refactor_tools.loaded(tmp_path) == {}
    assert refactor_tools.tools({}) == []


def test_a_tool_is_answered_by_the_module_that_offers_it(tmp_path):
    """covers: E11-F10-01/AC-1"""
    loaded = refactor_tools.loaded(_lib(tmp_path, move="extract"))
    assert refactor_tools.answer(loaded, tmp_path, "extract", {"a": 1}) == f"extract in {tmp_path.name}: {{'a': 1}}"
    with pytest.raises(ValueError, match="a wrong question"):
        refactor_tools.answer(loaded, tmp_path, "extract", {"wrong": True})
    with pytest.raises(ValueError, match="unknown tool score"):
        refactor_tools.answer(loaded, tmp_path, "score", {})


def test_each_tool_has_a_handler_that_answers_it(tmp_path):
    """covers: E11-F10-01/AC-1"""
    loaded = refactor_tools.loaded(_lib(tmp_path, score="score", check="check_refactor"))
    handlers = refactor_tools.handlers(loaded)
    assert list(handlers) == ["score", "check_refactor"]
    assert handlers["check_refactor"](tmp_path, {}) == f"check_refactor in {tmp_path.name}: {{}}"
    assert handlers["score"](tmp_path, {"f": "x"}) == f"score in {tmp_path.name}: {{'f': 'x'}}"


def test_every_name_is_a_module_name_and_the_real_lib_loads():
    """covers: E11-F10-01/AC-1"""
    assert all(n.isidentifier() for n in refactor_tools.NAMES)
    assert len(set(refactor_tools.NAMES)) == len(refactor_tools.NAMES) == 7
    assert set(refactor_tools.loaded()) <= set(refactor_tools.NAMES)


ENGINE = Path(__file__).resolve().parents[2]


def _engine(tmp_path: Path, **modules: str) -> Path:
    """The crissp tool and the registry copied into an engine of their own, with these stand-in tool modules."""
    (tmp_path / "tool").mkdir(parents=True)
    for name in ("server.py", "backlog_files.py", "pbi_format.py"):
        shutil.copy(ENGINE / "tool" / name, tmp_path / "tool" / name)
    lib = tmp_path / "testsuite" / "lib"
    lib.mkdir(parents=True)
    shutil.copy(ENGINE / "testsuite" / "lib" / "refactor_tools.py", lib)
    _lib(lib, **modules)
    return tmp_path / "tool" / "server.py"


def _mcp(server: Path, root: Path, *messages: dict) -> list[dict]:
    lines = "".join(json.dumps({"jsonrpc": "2.0", "id": n, **m}) + "\n" for n, m in enumerate(messages, 1))
    env = {"PATH": os.environ["PATH"], "CRISSP_ROOT": str(root), "HOME": str(root)}
    done = subprocess.run(
        [sys.executable, "-I", str(server)], input=lines, capture_output=True, text=True, env=env, check=True
    )
    return [json.loads(line) for line in done.stdout.splitlines()]


def test_a_module_dropped_into_lib_is_offered_and_answered_by_the_crissp_tool(tmp_path):
    """covers: E11-F10-01/AC-1 (the crissp tool itself, over MCP, with no other file changed)"""
    server = _engine(tmp_path / "engine", split="split")
    (tmp_path / "project").mkdir()
    listed, called = _mcp(
        server,
        tmp_path / "project",
        {"method": "tools/list"},
        {"method": "tools/call", "params": {"name": "split", "arguments": {"a": 1}}},
    )
    assert "split" in [t["name"] for t in listed["result"]["tools"]]
    assert called["result"]["content"][0]["text"] == "split in project: {'a': 1}"
    assert not called["result"].get("isError")


def test_a_module_not_there_is_left_out_by_the_crissp_tool(tmp_path):
    """covers: E11-F10-01/AC-1 (a missing one is left out)"""
    server = _engine(tmp_path / "engine")
    (tmp_path / "project").mkdir()
    listed, called = _mcp(
        server,
        tmp_path / "project",
        {"method": "tools/list"},
        {"method": "tools/call", "params": {"name": "split", "arguments": {}}},
    )
    names = {t["name"] for t in listed["result"]["tools"]}
    assert "brief" in names and not names & {"score", "split", "move", "extract", "check_refactor"}
    assert called["result"]["isError"] is True and "unknown tool split" in called["result"]["content"][0]["text"]
