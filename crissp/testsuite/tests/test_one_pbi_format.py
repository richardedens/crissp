"""E11-F12-02/AC-8: there is one PBI format, crissp/tool/pbi_format.py. backlog_amend keeps no copy of the field
layout, the labels in order, the column a value starts in or the PBI heading; backlog_files.py does not grow, and
its item ends at a complexity of at most 10, measured by the pinned lizard as the quality step measures it."""

import ast
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
LIB = REPO / "crissp" / "testsuite" / "lib"
sys.path.insert(0, str(LIB))
import quality

AMEND = LIB / "backlog_amend.py"
FILES = "crissp/tool/backlog_files.py"
LINES_ON_MAIN = 380  # quality._lines of backlog_files.py at 0613470, before E11-F12-02
COPIES = {"BODY", "INDENT", "WIDTH", "FIELDS"}  # the format's constants, now pbi_format's
LAYOUT = {"_field", "_span", "_value", "_insert_at", "_with_field"}  # the field layout, now pbi_format's
LITERALS = (ast.Constant, ast.Tuple, ast.List, ast.Dict, ast.Set)


def module_level() -> list[ast.stmt]:
    return ast.parse(AMEND.read_text()).body


def assigned(node: ast.stmt) -> list[str]:
    targets = node.targets if isinstance(node, ast.Assign) else [node.target]
    return [t.id for t in targets if isinstance(t, ast.Name)]


def literal_copies() -> list[str]:
    """The format's constants backlog_amend writes out itself (a literal), not taken from pbi_format."""
    found = []
    for node in module_level():
        if isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)) and isinstance(node.value, LITERALS):
            found += [name for name in assigned(node) if name in COPIES]
    return found


def heading_patterns() -> list[str]:
    """Every regular expression backlog_amend compiles at module level for a PBI heading (### E…)."""
    calls = [n for node in module_level() for n in ast.walk(node) if isinstance(n, ast.Call)]
    compiled = [c for c in calls if isinstance(c.func, ast.Attribute) and c.func.attr == "compile" and c.args]
    return [c.args[0].value for c in compiled if isinstance(c.args[0], ast.Constant) and "###" in str(c.args[0].value)]


def test_backlog_amend_has_no_copy_of_the_format_and_uses_pbi_format():
    """covers: E11-F12-02/AC-8"""
    assert literal_copies() == []
    assert heading_patterns() == []
    assert sorted(n.name for n in module_level() if isinstance(n, ast.FunctionDef) and n.name in LAYOUT) == []
    names = {n.id for n in ast.walk(ast.parse(AMEND.read_text())) if isinstance(n, ast.Name)}
    assert "pbi_format" in names  # it reads the one format


def test_backlog_files_does_not_grow():
    """covers: E11-F12-02/AC-8 (green before the change on purpose: the file must stay at or under its count)"""
    assert len(quality._lines(REPO, FILES)) <= LINES_ON_MAIN


def test_item_ends_at_a_complexity_of_at_most_ten(monkeypatch):
    """covers: E11-F12-02/AC-8"""
    monkeypatch.setenv("UV_OFFLINE", "1")  # the pinned lizard from uv's cache, never a download from PyPI
    try:
        measured = quality.complexity(REPO, [FILES], quality.runner)
    except quality.QualityError as e:
        pytest.skip(f"the pinned lizard is not in uv's cache here (the quality step fetches it): {e}")
    assert measured[f"{FILES}::item"]["ccn"] <= quality.COMPLEXITY == 10
