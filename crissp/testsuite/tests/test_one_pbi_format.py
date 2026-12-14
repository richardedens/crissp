"""E11-F12-02/AC-8: there is one PBI format, crissp/tool/pbi_format.py. backlog_amend keeps no copy of the labels in
order, the column a value starts in, the width or the PBI heading, under any name, and its quote and fields follow the
format; backlog_files.py does not grow, and its item ends at a complexity of at most 10 (ruff's C901, pinned)."""

import ast
import datetime
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
LIB = REPO / "crissp" / "testsuite" / "lib"
sys.path.insert(0, str(LIB))
import backlog_amend as ba
import quality
from approvals_file import Said

AMEND = LIB / "backlog_amend.py"
FILES = "crissp/tool/backlog_files.py"
LINES_ON_MAIN = 380  # quality._lines of backlog_files.py at 0613470, before E11-F12-02
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "E2-shop-amend.md"
_spec = importlib.util.spec_from_file_location("pbi_format_for_one_format", REPO / "crissp" / "tool" / "pbi_format.py")
fmt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fmt)


def _literal(node: ast.AST):
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def _compiled(node: ast.AST) -> bool:
    """A call of re.compile (or a compile of another name) with a pattern."""
    return (
        isinstance(node, ast.Call)
        and getattr(node.func, "attr", getattr(node.func, "id", "")) == "compile"
        and bool(node.args)
    )


def copies(source: str) -> list[str]:
    """Every literal of backlog_amend that is the format's own (BODY, INDENT, WIDTH), and every pattern for a PBI
    heading (###) it compiles, whatever the name it stands under, at module level or inline."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and type(node.value) is int and node.value in (fmt.INDENT, fmt.WIDTH):
            found.append(f"line {node.lineno}: {node.value}")
        if isinstance(node, (ast.Tuple, ast.List)) and tuple(_literal(node) or ()) == fmt.BODY:
            found.append(f"line {node.lineno}: BODY")
        if _compiled(node) and "###" in str(_literal(node.args[0])):
            found.append(f"line {node.lineno}: a PBI heading pattern")
    return found


def test_backlog_amend_has_no_copy_of_the_format_under_any_name_and_uses_pbi_format():
    """covers: E11-F12-02/AC-8"""
    source = AMEND.read_text()
    assert copies(source) == []
    assert copies("_INDENT = 11\nX = 120\nB = " + repr(fmt.BODY) + "\nP = re.compile(r'^### (E\\d+)')\n") == [
        "line 1: 11",
        "line 2: 120",
        "line 3: BODY",
        "line 4: a PBI heading pattern",
    ]  # the check itself sees a copy under another name
    assert "pbi_format" in {n.id for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Name)}


def test_amend_s_quote_and_fields_follow_the_format_s_column(tmp_path, monkeypatch):
    """covers: E11-F12-02/AC-8"""
    monkeypatch.setattr(ba.pbi_format, "INDENT", 14)
    (tmp_path / "crissp/backlog").mkdir(parents=True)
    (tmp_path / "crissp/backlog/E2-shop.md").write_bytes(FIXTURE.read_bytes())
    ba.propose(tmp_path, ba.Proposal(id="E2-F1-01", fields={"tests": "test_ten.py"}, why="ten is enough"))
    pbi = ba.locate(tmp_path, "E2-F1-01").block
    assert f"> {'Why':<14}ten is enough" in pbi and f"> {'Tests':<14}test_ten.py" in pbi
    said = Said(route="terminal", by="Owner", at=datetime.date.today().isoformat() + "T10:00:00+00:00")
    new = ba.applied(pbi, ba.parse(pbi)[0], said)
    assert any(line.startswith("History" + " " * 7 + datetime.date.today().isoformat()) for line in new.splitlines())


def test_backlog_files_does_not_grow():
    """covers: E11-F12-02/AC-8 (green before the change on purpose: the file must stay at or under its count)"""
    assert len(quality._lines(REPO, FILES)) <= LINES_ON_MAIN


def too_complex(path: Path) -> list[str]:
    """The functions of a file over a complexity of 10, by the pinned ruff (C901, crissp/testsuite/requirements.txt):
    their names. It fails, never skips, when ruff cannot measure."""
    argv = [sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache", "--select", "C901"]
    argv += ["--config", "lint.mccabe.max-complexity = 10", "--output-format", "json", str(path)]
    done = subprocess.run(argv, capture_output=True, text=True, check=False)  # a fixed argv
    assert done.returncode in (0, 1), f"ruff could not measure {path}: {done.stderr.strip()[-300:]}"
    return [found["message"].split("`")[1] for found in json.loads(done.stdout)]


def test_item_ends_at_a_complexity_of_at_most_ten(tmp_path):
    """covers: E11-F12-02/AC-8"""
    knot = tmp_path / "knot.py"
    knot.write_text("def item(x):\n" + "".join(f"    if x == {n}:\n        return {n}\n" for n in range(10)))
    assert too_complex(knot) == ["item"]  # the measure sees a function at 11
    assert "item" not in too_complex(REPO / FILES)
