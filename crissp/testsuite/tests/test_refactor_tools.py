"""E11-F10-01: the refactor tools are one module each (lib/refactor_<name>.py), loaded by the registry
(lib/refactor_tools.py) when they are there, and offered by the crissp tool with no other file changed."""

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
    lib = _lib(tmp_path, split="split", score="score")
    loaded = refactor_tools.loaded(lib)
    assert list(loaded) == ["score", "split"]
    assert [t["name"] for t in refactor_tools.tools(loaded)] == ["score", "split"]


def test_no_module_built_yet_offers_nothing(tmp_path):
    assert refactor_tools.loaded(tmp_path) == {}
    assert refactor_tools.tools({}) == []


def test_a_tool_is_answered_by_the_module_that_offers_it(tmp_path):
    loaded = refactor_tools.loaded(_lib(tmp_path, move="extract"))
    assert refactor_tools.answer(loaded, tmp_path, "extract", {"a": 1}) == f"extract in {tmp_path.name}: {{'a': 1}}"
    with pytest.raises(ValueError, match="a wrong question"):
        refactor_tools.answer(loaded, tmp_path, "extract", {"wrong": True})
    with pytest.raises(ValueError, match="unknown tool score"):
        refactor_tools.answer(loaded, tmp_path, "score", {})


def test_offer_adds_the_tools_and_their_handlers(tmp_path):
    loaded = refactor_tools.loaded(_lib(tmp_path, score="score", check="check_refactor"))
    tools, handlers = [{"name": "brief"}], {"brief": None}
    refactor_tools.offer(loaded, tools, handlers)
    assert [t["name"] for t in tools] == ["brief", "score", "check_refactor"]
    assert handlers["check_refactor"](tmp_path, {}) == f"check_refactor in {tmp_path.name}: {{}}"
    assert handlers["score"](tmp_path, {"f": "x"}) == f"score in {tmp_path.name}: {{'f': 'x'}}"


def test_every_name_is_a_module_name_and_the_real_lib_loads():
    assert all(n.isidentifier() for n in refactor_tools.NAMES)
    assert len(set(refactor_tools.NAMES)) == len(refactor_tools.NAMES) == 7
    assert set(refactor_tools.loaded()) <= set(refactor_tools.NAMES)
