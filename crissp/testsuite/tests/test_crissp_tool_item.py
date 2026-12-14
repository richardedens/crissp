"""E11-F12-02: the crissp tool's item writes a new PBI only with numbered criteria (AC-1: …), a coder (backend,
frontend or both) and standards (or —); a refused PBI writes nothing, and the answer says how it should look. A
written PBI carries its coder and Stage todo; item's schema says so, and amend can propose a coder. PBIs written
before this are read, moved, shown and amended as before. Fixture epics in tmp_path only, never the real backlog."""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_crissp_tool as base

srv = base.srv
EPIC = "crissp/backlog/E2-shop.md"
EXAMPLE = "AC-1: … AC-2: …"
PBI = {
    "feature": "E2-F1",
    "title": "Totals",
    "size": "S",
    "why": "a customer sees what they pay",
    "what": "the total under the list",
    "done_when": "AC-1: the total is the sum of the orders. AC-2: an empty list shows 0.",
    "tests": "test_totals.py",
    "standards": "—",
    "coder": "backend",
}
LOOSE = {
    "not numbered": "it works well",
    "text before AC-1": "First this. AC-1: the total is shown.",
    "a gap": "AC-1: the total. AC-3: the sum.",
    "a repeat": "AC-1: the total. AC-1: the sum.",
    "out of order": "AC-2: x. AC-1: y.",
    "empty": "",  # refused with how criteria look, not only "done_when is missing" (R6)
    "an empty criterion": "AC-1: the total. AC-2: AC-3: the sum.",
}


def pbi_format():
    """The one PBI format (crissp/tool/pbi_format.py), loaded by its path as the tool loads its modules."""
    spec = importlib.util.spec_from_file_location("pbi_format_for_item", base.SERVER.parent / "pbi_format.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def refused(root: Path, args: dict) -> str:
    """item's refusal of a new PBI, by the writer itself and by the tool over MCP; the epic file as it was."""
    before = (root / EPIC).read_bytes()
    with pytest.raises(ValueError) as said:
        srv.backlog_files.item(root, args)
    answer = srv.call(root, "item", args)
    assert answer.get("isError") and answer["content"][0]["text"] == str(said.value)
    assert (root / EPIC).read_bytes() == before and not list((root / "crissp/backlog").glob("*.tmp"))
    return str(said.value)


@pytest.mark.parametrize("done_when", LOOSE.values(), ids=LOOSE.keys())
def test_a_new_pbi_without_numbered_criteria_is_refused_shows_how_and_writes_nothing(tmp_path, done_when):
    """covers: E11-F12-02/AC-1"""
    assert EXAMPLE in refused(base._shop(tmp_path), PBI | {"done_when": done_when})


@pytest.mark.parametrize(
    "coder", [None, "", "tester", "Backend and frontend"], ids=["missing", "empty", "a role", "two"]
)
def test_a_new_pbi_without_one_of_the_three_coders_is_refused_names_them_and_writes_nothing(tmp_path, coder):
    """covers: E11-F12-02/AC-2"""
    args = {k: v for k, v in PBI.items() if k != "coder"} | ({} if coder is None else {"coder": coder})
    said = refused(base._shop(tmp_path), args)
    assert all(name in said for name in ("backend", "frontend", "both")), said


def test_empty_standards_are_refused_and_a_dash_is_accepted(tmp_path):
    """covers: E11-F12-02/AC-3 (today's behaviour, pinned: green before the change on purpose)"""
    root = base._shop(tmp_path)
    for standards in ("", "   "):
        assert refused(root, PBI | {"standards": standards}) == "standards is missing"
    assert refused(root, {k: v for k, v in PBI.items() if k != "standards"}) == "standards is missing"
    assert srv.call(root, "item", PBI)["content"][0]["text"] == f"E2-F1-05 written to {EPIC}"
    assert "Standards  —" in srv.backlog(root, {"id": "E2-F1-05"})


@pytest.mark.parametrize("coder", ["backend", "frontend", "both"])
def test_a_written_pbi_carries_its_coder_and_stage_todo_in_body_order(tmp_path, coder):
    """covers: E11-F12-02/AC-4"""
    root = base._shop(tmp_path)
    assert srv.backlog_files.item(root, PBI | {"coder": coder}) == f"E2-F1-05 written to {EPIC}"
    lines = srv.backlog(root, {"id": "E2-F1-05"}).splitlines()[1:]
    assert f"Coder      {coder}" in lines and "Stage      todo" in lines
    fmt = pbi_format()
    order = [fmt.BODY.index(line[: fmt.INDENT].rstrip()) for line in lines[1:] if not line.startswith(" ")]
    assert order == sorted(order) and order[-2:] == [fmt.BODY.index("Coder"), fmt.BODY.index("Stage")]


def test_the_criteria_of_a_written_pbi_are_read_back_in_order_wrapped_lines_included(tmp_path):
    """covers: E11-F12-02/AC-4"""
    fmt = pbi_format()
    root = base._shop(tmp_path)
    texts = [f"the {n}th total " + " ".join(f"rule{n}x{k}" for k in range(18)) + "." for n in range(1, 5)]
    done_when = " ".join(f"AC-{n}: {text}" for n, text in enumerate(texts, 1))
    srv.backlog_files.item(root, PBI | {"done_when": done_when})
    lines = srv.backlog(root, {"id": "E2-F1-05"}).splitlines()[1:]
    span = fmt.span(lines, "Done when")
    assert span[1] - span[0] > 1  # wrapped over field lines
    found = fmt.criteria(fmt.value(lines, "Done when"))
    assert [(c.id, c.number, c.text) for c in found] == [(f"AC-{n}", n, t) for n, t in enumerate(texts, 1)]


def test_the_old_fixture_epic_is_read_moved_shown_and_amended_as_before(tmp_path):
    """covers: E11-F12-02/AC-5 (PBIs without Coder or Stage, pinned: green before the change on purpose)"""
    root = base._shop(tmp_path)
    fixture = base.SHOP.read_text()
    statuses = {i["id"]: i["status"] for i in srv.items(root) if i["id"].startswith("E2-")}
    assert statuses == {"E2-F1-01": "doing", "E2-F1-02": "todo", "E2-F1-03": "done", "E2-F1-04": "todo"} | {
        "E2-F2-01": "todo"
    }
    shown = srv.backlog(root, {"id": "E2-F1-02"})
    assert shown == EPIC + "\n" + fixture[fixture.index("### E2-F1-02") : fixture.index("### E2-F1-03")].strip()
    assert srv.item(root, {"id": "E2-F1-02", "status": "doing"}) == f"E2-F1-02 [todo] → [doing], in {EPIC}"
    moved = (root / EPIC).read_text()
    assert moved == fixture.replace(re.search(r"### E2-F1-02 .*", fixture)[0], re.search(r"### E2-F1-02 .*", moved)[0])
    assert "isError" not in base._amend(root, id="E2-F1-01", done_when=base.PROPOSED, why="ten is enough")
    assert f"Done when  {base.WAS}" in srv.backlog(root, {"id": "E2-F1-01"})


def _property(tool: str, key: str) -> dict:
    return next(t for t in srv.TOOLS if t["name"] == tool)["inputSchema"]["properties"][key]


def test_item_s_schema_offers_the_three_coders_and_describes_numbered_criteria():
    """covers: E11-F12-02/AC-6"""
    coder = _property("item", "coder")
    assert coder["type"] == "string" and coder["enum"] == list(pbi_format().CODERS)
    assert set(coder["enum"]) == {"backend", "frontend", "both"}
    assert "AC-1:" in _property("item", "done_when")["description"]


def test_amend_s_schema_is_made_from_what_a_pbi_may_change_and_offers_the_coders():
    """covers: E11-F12-02/AC-6"""
    fmt = pbi_format()
    schema = next(t for t in srv.TOOLS if t["name"] == "amend")["inputSchema"]
    assert set(schema["properties"]) == {"id", "why"} | set(fmt.AMENDABLE) and "coder" in schema["properties"]
    assert _property("amend", "coder")["enum"] == list(fmt.CODERS)


def test_amend_proposes_a_coder_and_refuses_any_other_value(tmp_path):
    """covers: E11-F12-02/AC-6"""
    root = base._shop(tmp_path)
    before = (root / EPIC).read_bytes()
    for wrong in ("tester", "", "Backend and frontend"):
        assert base._amend(root, id="E2-F1-02", coder=wrong, why="the screen too").get("isError"), wrong
    assert (root / EPIC).read_bytes() == before
    said = base._amend(root, id="E2-F1-02", coder="frontend", why="the screen too")
    assert "isError" not in said and "crissp approve amendment E2-F1-02" in said["content"][0]["text"]
    assert "frontend" in srv.backlog(root, {"id": "E2-F1-02"}).split("> Amendment proposed", 1)[1]
