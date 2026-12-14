"""E11-F12-02: crissp/tool/pbi_format.py is the one PBI format, pure and standard library only: its labels in order,
the column a value starts in, the width, the heading, the coders, what amend may change, a field's lines, reading and
placing a field in a PBI's lines, the numbered criteria, why criteria are not numbered, the refusals of a new PBI and
a new PBI's text. Pure tests: no file is written. Until the module exists this file fails on import (a right red)."""

import importlib.util
import re
from collections.abc import Mapping
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[2] / "tool"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "E2-shop-amend.md"
_spec = importlib.util.spec_from_file_location("pbi_format_under_test", TOOL / "pbi_format.py")
fmt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fmt)

NUMBERED = "AC-1: the list shows every order. AC-2: a cancelled order is gone. AC-3: the total is the sum."
EXAMPLE = "AC-1: … AC-2: …"  # how the refusal shows numbered criteria (AC-1)
NOT_NUMBERED = {
    "no AC-1": "the list shows every order",
    "starts at AC-2": "AC-2: the list shows every order.",
    "text before AC-1": "First this. AC-1: the list shows every order.",
    "a gap": "AC-1: the list. AC-3: the total.",
    "a repeat": "AC-1: the list. AC-1: the total.",
    "out of order": "AC-2: x. AC-1: y.",
    "an empty criterion": "AC-1: the list. AC-2: AC-3: the total.",
    "an empty last criterion": "AC-1: the list. AC-2:",
    "empty": "",
}
FIELDS = {
    "why": "a customer sees their orders",
    "what": "a list of the orders, newest first",
    "done_when": NUMBERED,
    "tests": "test_orders.py",
    "standards": "—",
    "depends": "—",
    "coder": "backend",
}


def fixture_block(pbi: str) -> list[str]:
    """The lines of one PBI of the old fixture epic (written before this PBI): its heading up to the next heading."""
    text = FIXTURE.read_text()
    start = text.index(f"### {pbi} · ")
    nxt = re.compile(r"^#{1,3} ", re.MULTILINE).search(text, text.index("\n", start))
    return text[start : nxt.start() if nxt else len(text)].rstrip("\n").split("\n")


def labels(lines: list[str]) -> list[str]:
    """The field labels of a PBI's lines, in the order they stand (a wrapped line has none)."""
    return [line[: fmt.INDENT].rstrip() for line in lines[1:] if line and not line.startswith(" ")]


def test_the_body_is_the_labels_in_order_padded_to_eleven_columns_and_120_wide():
    """covers: E11-F12-02/AC-4"""
    assert fmt.BODY == (
        "Why",
        "What",
        "Design",
        "Done when",
        "Tests",
        "Standards",
        "Depends",
        "Coder",
        "Stage",
        "History",
    )
    assert fmt.INDENT == 11 and fmt.WIDTH == 120
    assert all(":" not in label and len(label) < fmt.INDENT for label in fmt.BODY)


def test_the_coders_are_backend_frontend_and_both():
    """covers: E11-F12-02/AC-2"""
    assert set(fmt.CODERS) == {"backend", "frontend", "both"} and len(fmt.CODERS) == 3


def test_amend_may_change_the_pbi_s_fields_and_its_coder_never_its_stage_or_history():
    """covers: E11-F12-02/AC-6"""
    assert set(fmt.AMENDABLE) == {"title", "what", "design", "done_when", "tests", "standards", "size", "coder"}


@pytest.mark.parametrize("status", ["todo", "doing", "review", "done", "parked"])
def test_the_one_heading_reads_a_pbi_of_every_status_old_ids_included(status):
    """covers: E11-F12-02/AC-5"""
    assert isinstance(fmt.HEADING, re.Pattern)
    for line in (
        f"{'### E2-F1-01 · List the orders':<88} [{status}] [M]",
        f"### E1-03 · Security suite   [{status}]",  # an item from before features, without a size
    ):
        assert fmt.HEADING.search(line), line
    assert not fmt.HEADING.search(f"{'## E2-F1 · Orders':<88} [{status}]")  # a feature is no PBI


def test_render_is_a_table_by_label():
    """covers: E11-F12-02/AC-8"""
    assert isinstance(fmt.RENDER, Mapping) and set(fmt.RENDER) <= set(fmt.BODY)


def test_a_field_is_its_label_padded_and_its_value_wrapped_under_it():
    """covers: E11-F12-02/AC-4"""
    assert fmt.field_lines("Coder", "backend") == ["Coder      backend"]
    assert fmt.field_lines("Stage", "todo") == ["Stage      todo"]
    long = " ".join(f"word{n}" for n in range(60))
    lines = fmt.field_lines("Why", long)
    assert len(lines) > 1 and lines[0].startswith("Why        word0")
    assert all(len(line) <= fmt.WIDTH for line in lines)
    assert all(line.startswith(" " * fmt.INDENT) and line[fmt.INDENT] != " " for line in lines[1:])
    assert " ".join(" ".join(lines)[fmt.INDENT :].split()) == long


@pytest.mark.parametrize("before", range(1, 120, 3))
def test_a_rule_id_and_a_long_path_at_the_wrap_point_come_back_whole(before):
    """covers: E11-F12-02/AC-4 (the field layout: never a break at a hyphen or inside a word, F-231)"""
    path = "crissp/testsuite/lib/" + "a_very_long_module_name_" * 5 + "with-hyphens-in-it.py"
    text = "w" * before + " applies AI-SDLC-014 and TEST-ROLE-003 to " + path + " and AI-SDLC-016 too"
    lines = fmt.field_lines("Standards", text)
    assert fmt.value(["### E2-F1-09 · x   [todo] [S]", *lines], "Standards") == text
    words = [word for line in lines for word in line[fmt.INDENT :].split()]
    assert {"AI-SDLC-014", "TEST-ROLE-003", "AI-SDLC-016", path} <= set(words)


def test_span_and_value_read_a_field_of_a_pbi_written_before_this_one():
    """covers: E11-F12-02/AC-5"""
    lines = fixture_block("E2-F1-01")
    at = lines.index("Done when  AC-1: the list shows every order.")
    assert fmt.span(lines, "Done when") == (at, at + 1)
    assert fmt.value(lines, "Done when") == "AC-1: the list shows every order."
    assert fmt.value(lines, "What") == "a list of the orders, newest first"
    export = fixture_block("E2-F1-04")  # a PBI without Done when, Tests, Standards or Depends
    assert fmt.span(export, "Done when") is None and fmt.value(export, "Done when") == ""


def test_value_joins_a_wrapped_field_into_one_line():
    """covers: E11-F12-02/AC-4"""
    long = " ".join(f"word{n}" for n in range(60))
    lines = ["### E2-F1-09 · A long one   [todo] [S]", *fmt.field_lines("Why", long), "Tests      t.py"]
    assert fmt.span(lines, "Why") == (1, len(lines) - 1)
    assert fmt.value(lines, "Why") == long


def test_with_field_replaces_a_field_or_puts_a_new_one_in_body_order():
    """covers: E11-F12-02/AC-4"""
    lines = fixture_block("E2-F1-01")
    replaced = fmt.with_field(lines, "Tests", "test_orders.py and test_last_ten.py")
    assert fmt.value(replaced, "Tests") == "test_orders.py and test_last_ten.py"
    assert [line for line in replaced if not line.startswith("Tests")] == [
        line for line in lines if not line.startswith("Tests")
    ]
    added = fmt.with_field(fmt.with_field(lines, "Stage", "todo"), "Coder", "frontend")
    assert labels(added) == ["Why", "What", "Done when", "Tests", "Standards", "Depends", "Coder", "Stage"]
    assert "Coder      frontend" in added and "Stage      todo" in added
    export = fmt.with_field(fixture_block("E2-F1-04"), "Tests", "test_export.py")
    assert labels(export) == ["Why", "What", "Tests"]


def test_appended_adds_one_more_entry_after_the_last_of_its_label():
    """covers: E11-F12-02/AC-5"""
    lines = fmt.with_field(fixture_block("E2-F1-01"), "Stage", "todo")
    once = fmt.appended(lines, "History", "2026-12-14 amended. first")
    twice = fmt.appended(once, "History", "2026-12-15 amended. second")
    assert labels(twice) == ["Why", "What", "Done when", "Tests", "Standards", "Depends", "Stage", "History", "History"]
    assert twice[-2:] == ["History    2026-12-14 amended. first", "History    2026-12-15 amended. second"]
    assert twice[: len(lines)] == lines  # what was there stays as it was


def test_criteria_are_read_in_order_with_their_id_number_and_text():
    """covers: E11-F12-02/AC-4"""
    found = fmt.criteria(NUMBERED)
    assert [(c.id, c.number, c.text) for c in found] == [
        ("AC-1", 1, "the list shows every order."),
        ("AC-2", 2, "a cancelled order is gone."),
        ("AC-3", 3, "the total is the sum."),
    ]


def test_criteria_wrapped_over_field_lines_are_read_whole():
    """covers: E11-F12-02/AC-4"""
    texts = [f"criterion {n} says " + " ".join(f"thing{n}x{k}" for k in range(14)) + "." for n in range(1, 12)]
    done_when = " ".join(f"AC-{n}: {text}" for n, text in enumerate(texts, 1))
    lines = fmt.field_lines("Done when", done_when)
    assert len(lines) > 11  # wrapped, a criterion over two lines
    wrapped = "\n".join(lines)[fmt.INDENT :]
    found = fmt.criteria(wrapped)
    assert [c.id for c in found] == [f"AC-{n}" for n in range(1, 12)]
    assert [c.number for c in found] == list(range(1, 12)) and [c.text for c in found] == texts


@pytest.mark.parametrize("text", ["", "it says old", "works well", "see AC-1 for that", "AC-", "AC-x: y"])
def test_criteria_of_text_that_is_not_numbered_are_none(text):
    """covers: E11-F12-02/AC-5"""
    assert fmt.criteria(text) == []


@pytest.mark.parametrize(
    "text", [*NOT_NUMBERED.values(), "AC-0: zero", "AC-99999999999999999999: big", "AC-1:", "AC-1::", "\n\n", "AC-1 x"]
)
def test_criteria_never_raise(text):
    """covers: E11-F12-02/AC-5"""
    assert isinstance(fmt.criteria(text), list)


def test_numbered_criteria_have_no_reason():
    """covers: E11-F12-02/AC-1"""
    assert fmt.unnumbered(NUMBERED) is None
    assert fmt.unnumbered("AC-1: one criterion only.") is None


@pytest.mark.parametrize("text", NOT_NUMBERED.values(), ids=NOT_NUMBERED.keys())
def test_criteria_that_are_not_numbered_get_a_reason(text):
    """covers: E11-F12-02/AC-1"""
    reason = fmt.unnumbered(text)
    assert isinstance(reason, str) and reason.strip()


@pytest.mark.parametrize("text", NOT_NUMBERED.values(), ids=NOT_NUMBERED.keys())
def test_a_new_pbi_without_numbered_criteria_is_refused_with_how_they_look(text):
    """covers: E11-F12-02/AC-1"""
    with pytest.raises(ValueError, match=re.escape(EXAMPLE)):
        fmt.checked(FIELDS | {"done_when": text})


@pytest.mark.parametrize("coder", [None, "", "tester", "architect", "backend and frontend"])
def test_a_new_pbi_without_a_coder_of_the_three_is_refused_and_the_three_are_named(coder):
    """covers: E11-F12-02/AC-2"""
    fields = {k: v for k, v in FIELDS.items() if k != "coder"} | ({} if coder is None else {"coder": coder})
    with pytest.raises(ValueError) as refused:
        fmt.checked(fields)
    assert all(name in str(refused.value) for name in ("backend", "frontend", "both"))


def test_a_new_pbi_with_numbered_criteria_and_a_coder_passes():
    """covers: E11-F12-02/AC-2"""
    for coder in (*fmt.CODERS, "backend", "frontend", "both"):
        assert fmt.checked(FIELDS | {"coder": coder}) is None


def test_a_new_pbi_carries_its_coder_and_stage_todo_in_body_order():
    """covers: E11-F12-02/AC-4"""
    text = fmt.block("E2-F1-05", "List the orders", "S", FIELDS)
    lines = text.rstrip("\n").split("\n")
    assert lines[0] == f"{'### E2-F1-05 · List the orders':<88} [todo] [S]" and fmt.HEADING.search(lines[0])
    assert labels(lines) == ["Why", "What", "Done when", "Tests", "Standards", "Depends", "Coder", "Stage"]
    assert "Coder      backend" in lines and "Stage      todo" in lines
    order = [fmt.BODY.index(label) for label in labels(lines)]
    assert order == sorted(order) and all(len(line) <= fmt.WIDTH for line in lines)
    assert [c.id for c in fmt.criteria(fmt.value(lines, "Done when"))] == ["AC-1", "AC-2", "AC-3"]
