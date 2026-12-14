"""E11-F11-07: a PBI is amended only with the product owner's yes (lib/backlog_amend.py). propose writes the proposal
below the PBI and leaves the PBI's own text as it is; parse reads the proposals that wait; applied (pure) puts the
proposed fields in and keeps the old text, why, who and via in the PBI's history. Fixture epic files in tmp_path
only, never the real backlog."""

import datetime
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import backlog_amend as ba
from approvals_file import Said

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "E2-shop-amend.md"
EPIC = "crissp/backlog/E2-shop.md"
SAID = Said(route="terminal", by="Owner", at="2026-12-14T10:00:00+00:00")
LABELS = {"what": "What", "done_when": "Done when", "tests": "Tests", "standards": "Standards"}


def project(tmp_path: Path) -> Path:
    (tmp_path / EPIC).parent.mkdir(parents=True)
    (tmp_path / EPIC).write_bytes(FIXTURE.read_bytes())
    return tmp_path


def span(text: str, pbi: str) -> tuple[int, int]:
    """Where a PBI's block is in an epic's text: its heading up to the next heading of level 1 to 3."""
    start = text.index(f"### {pbi} · ")
    nxt = re.compile(r"^#{1,3} ", re.MULTILINE).search(text, text.index("\n", start))
    return start, nxt.start() if nxt else len(text)


def block(root: Path, pbi: str) -> str:
    text = (root / EPIC).read_text()
    start, end = span(text, pbi)
    return text[start:end]


def value(text: str, label: str) -> str:
    """A field's value (its line and the indented lines under it), whitespace made one space."""
    lines = text.splitlines()
    at = next(n for n, line in enumerate(lines) if line.startswith(label + " "))
    parts = [lines[at][len(label) :]]
    for line in lines[at + 1 :]:
        if not line.startswith(" " * 11):
            break
        parts.append(line)
    return " ".join(" ".join(parts).split())


def history(text: str) -> str:
    """Every History field of a PBI, whitespace made one space."""
    lines = text.splitlines()
    starts = [n for n, line in enumerate(lines) if line.startswith("History ")]
    return " ".join(value("\n".join(lines[n:]), "History") for n in starts)


def proposed(root: Path, pbi: str, fields: dict, why: str = "the design changed") -> str:
    return ba.propose(root, ba.Proposal(id=pbi, fields=fields, why=why))


def test_a_proposal_lands_below_the_pbi_and_leaves_its_text_as_it_was(tmp_path):
    """covers: E11-F11-07/AC-1"""
    root = project(tmp_path)
    before = (root / EPIC).read_text()
    start, end = span(before, "E2-F1-01")
    answer = proposed(root, "E2-F1-01", {"done_when": "AC-1: the list shows the last ten orders."})
    after = (root / EPIC).read_text()
    own = before[start:end].rstrip("\n")
    assert after.startswith(before[:start] + own) and after.endswith(before[end:])
    added = " ".join(after[len(before[:start] + own) : len(after) - len(before[end:])].split())
    assert "AC-1: the list shows the last ten orders." in added and "the design changed" in added
    assert datetime.date.today().isoformat() in added
    assert "crissp approve amendment E2-F1-01" in answer


def test_the_waiting_proposal_is_read_back_from_the_pbi(tmp_path):
    """covers: E11-F11-07/AC-1"""
    root = project(tmp_path)
    assert ba.parse(block(root, "E2-F1-01")) == []
    fields = {"what": "a list of the last ten orders", "tests": "test_orders.py and test_last_ten.py"}
    proposed(root, "E2-F1-01", fields, "ten is enough")
    (waiting,) = ba.parse(block(root, "E2-F1-01"))
    assert waiting.fields == fields and waiting.why == "ten is enough"
    assert waiting.date == datetime.date.today().isoformat()
    assert ba.parse(block(root, "E2-F1-02")) == []  # the next PBI has none


@pytest.mark.parametrize(
    ("proposal", "says"),
    [
        (("E2-F1-99", {"title": "x"}, "a reason"), "E2-F1-99"),
        (("E2-F1-01", {"colour": "red"}, "a reason"), "colour"),
        (("E2-F1-01", {"title": "x"}, "   "), "why"),
        (("E2-F1-03", {"title": "x"}, "a reason"), "done"),
    ],
    ids=["an unknown id", "a field no PBI has", "an empty why", "a done PBI"],
)
def test_a_proposal_that_cannot_be_is_refused_and_says_why(tmp_path, proposal, says):
    """covers: E11-F11-07/AC-1"""
    root = project(tmp_path)
    before = (root / EPIC).read_bytes()
    with pytest.raises((LookupError, ValueError), match=says):
        proposed(root, *proposal)
    assert (root / EPIC).read_bytes() == before


def test_applied_puts_the_proposed_fields_in_and_keeps_the_old_in_the_history(tmp_path):
    """covers: E11-F11-07/AC-3"""
    root = project(tmp_path)
    proposed(root, "E2-F1-01", {"done_when": "AC-1: the list shows the last ten orders."}, "ten is enough")
    pbi = block(root, "E2-F1-01")
    (waiting,) = ba.parse(pbi)
    new = ba.applied(pbi, waiting, SAID)
    assert value(new, "Done when") == "AC-1: the list shows the last ten orders."
    assert value(new, "What") == "a list of the orders, newest first"  # what was not proposed stays
    kept = history(new)
    for said in ("AC-1: the list shows every order.", "ten is enough", "Owner", "terminal"):
        assert said in kept, said
    assert ba.parse(new) == []  # applied: it no longer waits


def test_every_proposed_field_is_applied_at_once(tmp_path):
    """covers: E11-F11-07/AC-3"""
    root = project(tmp_path)
    fields = {"what": "a list of ten", "tests": "test_ten.py", "standards": "TEST-BEH-001"}
    proposed(root, "E2-F1-01", fields)
    pbi = block(root, "E2-F1-01")
    new = ba.applied(pbi, ba.parse(pbi)[0], SAID)
    assert {key: value(new, LABELS[key]) for key in fields} == fields
    assert "a list of the orders, newest first" in history(new) and "test_orders.py" in history(new)


def test_a_new_title_and_size_change_the_heading_and_keep_the_status(tmp_path):
    """covers: E11-F11-07/AC-3"""
    root = project(tmp_path)
    proposed(root, "E2-F1-01", {"title": "List the last ten orders", "size": "L"})
    pbi = block(root, "E2-F1-01")
    new = ba.applied(pbi, ba.parse(pbi)[0], SAID)
    heading = new.splitlines()[0]
    assert re.fullmatch(r"### E2-F1-01 · List the last ten orders\s+\[doing\] \[L\]", heading), heading
    assert "List the orders" in history(new) and re.search(r"\bM\b", history(new))


def test_applied_writes_nothing_itself(tmp_path):
    """covers: E11-F11-07/AC-6"""
    root = project(tmp_path)
    proposed(root, "E2-F1-01", {"title": "List the last ten orders"})
    before = (root / EPIC).read_bytes()
    pbi = block(root, "E2-F1-01")
    ba.applied(pbi, ba.parse(pbi)[0], SAID)
    assert (root / EPIC).read_bytes() == before
    assert len(ba.parse(block(root, "E2-F1-01"))) == 1  # it still waits for the product owner


def test_a_field_the_pbi_lacks_is_added_with_no_old_value(tmp_path):
    """covers: E11-F11-07/AC-1, E11-F11-07/AC-3"""
    root = project(tmp_path)
    proposed(root, "E2-F1-04", {"tests": "test_export.py"}, "the export needs a test")
    pbi = block(root, "E2-F1-04")
    new = ba.applied(pbi, ba.parse(pbi)[0], SAID)
    assert value(new, "Tests") == "test_export.py"
    kept = history(new)
    assert "the export needs a test" in kept and "Owner" in kept and "terminal" in kept
    assert "a download" not in kept and "a customer keeps their orders" not in kept  # no other field taken as the old
