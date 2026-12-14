"""E11-F11-07: crissp approve amendment [<id>] (lib/approve_amendment.py), like crissp approve test. It shows each field
now and proposed, asks on crissp approve's route (lib/approval_route.py: the product owner's agent's own question, a
terminal with a person at it, a trusted platform's signature), and writes the amendment only after their yes. Without
an id, every waiting amendment is in one question. Stand-ins only: a stand-in terminal, a stand-in session log reader,
a test key pair; fixture epic files in tmp_path, never the real backlog."""

import base64
import datetime
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approval_route
import approve_amendment
import approvers
import asked
import backlog_amend as ba
import gatekeep
import signed

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "E2-shop-amend.md"
EPIC = "crissp/backlog/E2-shop.md"
OLD, NEW = "AC-1: the list shows every order.", "AC-1: the list shows the last ten orders."
OTHER = "AC-1: a paid order says paid and sends a receipt."
SEED = bytes(range(32))
NOW = datetime.datetime(2026, 12, 14, 10, 0, tzinfo=datetime.UTC)
BY = "Pat <pat@example.org>"


@pytest.fixture(autouse=True)
def no_session_logs(monkeypatch):
    """Never the developer's own Claude Code or Vibe logs: no answer there unless a test gives one."""
    monkeypatch.setattr(approve_amendment.asked, "heard", lambda *a, **k: None)
    monkeypatch.setattr(gatekeep.asked, "answered", lambda *a, **k: None)


def run_git(root: Path, *words: str) -> None:
    subprocess.run(["git", *words], cwd=root, check=True, capture_output=True)


def trusting(root: Path) -> None:
    """approvers.json trusts DevOS with the test key, approved by the product owner at their terminal."""
    key = base64.b64encode(signed.public_key(SEED)).decode()
    (root / approvers.APPROVERS).parent.mkdir(parents=True, exist_ok=True)
    (root / approvers.APPROVERS).write_text(json.dumps({"approvers": [{"via": "DevOS", "key": key}]}))
    gatekeep.approve(root, [approvers.APPROVERS], "trust DevOS", gatekeep.Yes(ask=lambda q: True), out=io.StringIO())


def project(tmp_path: Path, *, trust: bool = False) -> Path:
    """A git repository with the fixture epic and one amendment of E2-F1-01 waiting (and one of E2-F2-01)."""
    run_git(tmp_path, "init", "-q")
    run_git(tmp_path, "config", "user.name", "Owner")
    run_git(tmp_path, "config", "user.email", "owner@example.org")
    (tmp_path / EPIC).parent.mkdir(parents=True)
    (tmp_path / EPIC).write_bytes(FIXTURE.read_bytes())
    if trust:
        trusting(tmp_path)
    ba.propose(tmp_path, ba.Proposal(id="E2-F1-01", fields={"done_when": NEW}, why="ten is enough"))
    ba.propose(tmp_path, ba.Proposal(id="E2-F2-01", fields={"done_when": OTHER}, why="a receipt too"))
    run_git(tmp_path, "add", "-A")
    run_git(tmp_path, "commit", "-q", "-m", "the fixture")
    return tmp_path


def epic(root: Path) -> str:
    return " ".join((root / EPIC).read_text().split())


def terminal(answer: bool, seen: list | None = None) -> approval_route.Yes:
    asked_ = seen if seen is not None else []
    return approval_route.Yes(ask=lambda q: asked_.append(q) or answer, now=lambda: NOW)


def approved(root: Path, pbi: str) -> bool:
    """The amendment of this PBI was applied: none of it waits any more."""
    text = (root / EPIC).read_text()
    start = text.index(f"### {pbi} · ")
    end = text.find("\n### ", start + 1)
    return ba.parse(text[start : end if end != -1 else len(text)]) == []


def test_the_terminal_shows_each_field_now_and_proposed_and_the_yes_applies_it(tmp_path):
    """covers: E11-F11-07/AC-2, E11-F11-07/AC-3"""
    root = project(tmp_path)
    seen = []
    assert approve_amendment.approve(root, ["E2-F1-01"], terminal(True, seen), out=io.StringIO()) == 0
    (question,) = seen
    for shown in ("E2-F1-01", OLD, NEW, "ten is enough"):
        assert shown in " ".join(question.split()), shown
    assert question.index("ten") < question.index("Type approve")
    assert approved(root, "E2-F1-01") and not approved(root, "E2-F2-01")  # only the one named
    assert f"Done when {NEW}" in epic(root)
    for kept in (OLD, "ten is enough", "Owner", "terminal"):
        assert kept in epic(root), kept


def test_without_the_yes_nothing_changes_and_it_says_how_to_ask(tmp_path):
    """covers: E11-F11-07/AC-2"""
    root = project(tmp_path)
    before, out = (root / EPIC).read_bytes(), io.StringIO()
    assert approve_amendment.approve(root, ["E2-F1-01"], terminal(False), out=out) == 1
    assert (root / EPIC).read_bytes() == before
    said = " ".join(out.getvalue().split())
    assert "AskUserQuestion" in said and "crissp approve amendment E2-F1-01" in said and NEW in said


def test_the_owners_answer_in_their_agents_own_question_is_the_yes(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-2, E11-F11-07/AC-3"""
    root = project(tmp_path)
    heard = []
    monkeypatch.setattr(approve_amendment.asked, "heard", lambda r, q: heard.append(q) or "Claude Code")
    never = approval_route.Yes(ask=lambda q: pytest.fail("the terminal is not asked"), now=lambda: NOW)
    assert approve_amendment.approve(root, ["E2-F1-01"], never, out=io.StringIO()) == 0
    (question,) = heard
    assert question.startswith("crissp approve A-") and NEW in " ".join(question.split())
    assert approved(root, "E2-F1-01") and "Claude Code" in epic(root)


def signing(monkeypatch, meanwhile=lambda: None) -> None:
    """Stand in for a trusted platform: it signs exactly what crissp asks the product owner, as DevOS would; meanwhile
    runs after the question was asked and before the signed answer comes back."""
    real, via = approve_amendment.said, "DevOS"

    def said(asking, yes, out):
        meanwhile()
        files = {rel: hashlib.sha256(data).hexdigest() if data is not None else "" for rel, data in asking.contents}
        payload = {"approval": asked.code(asking.contents, asking.why), "at": "2026-12-14T09:55:00+00:00"}
        payload |= {"by": BY, "files": files, "via": via, "why": asking.why}
        platform = {"by": BY, "via": via, "answer": signed.make(payload, SEED)}
        return real(asking, approval_route.Yes(platform=platform, now=lambda: NOW), out)

    monkeypatch.setattr(approve_amendment, "said", said)


def test_a_trusted_platforms_signature_is_the_yes(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-2, E11-F11-07/AC-3"""
    root = project(tmp_path, trust=True)
    signing(monkeypatch)
    assert approve_amendment.approve(root, ["E2-F1-01"], terminal(False), out=io.StringIO()) == 0
    assert approved(root, "E2-F1-01") and BY in epic(root) and "DevOS" in epic(root)


def test_a_forged_signature_changes_nothing(tmp_path):
    """covers: E11-F11-07/AC-2"""
    root = project(tmp_path, trust=True)
    before, out = (root / EPIC).read_bytes(), io.StringIO()
    forged = approval_route.Yes(ask=lambda q: True, platform={"by": BY, "via": "DevOS", "answer": "forged.answer"})
    assert approve_amendment.approve(root, ["E2-F1-01"], forged, out=out) == 1
    assert (root / EPIC).read_bytes() == before
    assert "is not from an approver trusted for DevOS" in out.getvalue()


def test_without_an_id_every_waiting_amendment_is_in_one_question_and_one_yes(tmp_path):
    """covers: E11-F11-07/AC-4"""
    root = project(tmp_path)
    seen = []
    assert approve_amendment.approve(root, [], terminal(True, seen), out=io.StringIO()) == 0
    (question,) = seen
    for shown in ("E2-F1-01", OLD, NEW, "E2-F2-01", OTHER):
        assert shown in " ".join(question.split()), shown
    assert approved(root, "E2-F1-01") and approved(root, "E2-F2-01")
    assert f"Done when {NEW}" in epic(root) and f"Done when {OTHER}" in epic(root)


def test_without_an_id_and_without_the_yes_none_is_applied(tmp_path):
    """covers: E11-F11-07/AC-4"""
    root = project(tmp_path)
    before = (root / EPIC).read_bytes()
    assert approve_amendment.approve(root, [], terminal(False), out=io.StringIO()) == 1
    assert (root / EPIC).read_bytes() == before


@pytest.mark.parametrize(
    ("words", "code", "says"),
    [
        (["E2-F1-01", "E2-F2-01"], 2, "usage: crissp approve amendment"),
        (["E2-F1-99"], 1, "E2-F1-99"),
        (["E2-F1-02"], 1, "E2-F1-02"),
    ],
    ids=["two ids", "an unknown id", "an id with no amendment waiting"],
)
def test_what_cannot_be_approved_says_why_and_changes_nothing(tmp_path, words, code, says):
    """covers: E11-F11-07/AC-2"""
    root = project(tmp_path)
    before, out = (root / EPIC).read_bytes(), io.StringIO()
    assert approve_amendment.approve(root, words, terminal(True), out=out) == code
    assert says in out.getvalue() and (root / EPIC).read_bytes() == before


def test_main_reads_the_id_and_a_platform(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-2"""
    calls = []
    monkeypatch.setattr(approve_amendment, "approve", lambda root, words, yes: calls.append((root, words, yes)) or 0)
    assert approve_amendment.main(["E2-F1-01"], tmp_path) == 0
    assert calls[-1] == (tmp_path.resolve(), ["E2-F1-01"], approval_route.ASK)
    assert approve_amendment.main(["--by", BY, "--via", "DevOS", "--answer", "t"], tmp_path) == 0
    assert calls[-1][1] == [] and calls[-1][2].platform == {"by": BY, "via": "DevOS", "answer": "t"}


def test_crissp_approve_amendment_goes_to_the_amendments_route(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-2, E11-F11-07/AC-6"""
    seen = []
    monkeypatch.setattr(approve_amendment, "main", lambda argv, root=None: seen.append((argv, root)) or 0)
    assert gatekeep.main(["amendment", "E2-F1-01"], tmp_path) == 0
    assert gatekeep.main(["amendment"], tmp_path) == 0
    assert seen == [(["E2-F1-01"], tmp_path.resolve()), ([], tmp_path.resolve())]


LATE = {"title": "List the late orders"}


def propose_late(root: Path) -> None:
    """Another proposal, written while the product owner reads the question: they never see it."""
    ba.propose(root, ba.Proposal(id="E2-F1-01", fields=LATE, why="proposed late"))


def unseen_applied(root: Path) -> bool:
    """The late proposal is in the PBI's heading, or recorded in its history with the yes."""
    lines = (root / EPIC).read_text().splitlines()
    heading = next(line for line in lines if line.startswith("### E2-F1-01 · "))
    return LATE["title"] in heading or "proposed late" in recorded(lines)


def recorded(lines: list[str]) -> str:
    """The PBI's History fields (each line labelled History and the indented lines under it), one space apart: never
    a proposal that still waits."""
    kept, inside = [], False
    for line in lines:
        inside = line.startswith("History ") or (inside and line.startswith(" " * 11))
        kept += [line] if inside else []
    return " ".join(" ".join(kept).split())


def late_kept(root: Path, kept: dict) -> None:
    """The late proposal, and the epic file's bytes just after it was written."""
    propose_late(root)
    kept["epic"] = (root / EPIC).read_bytes()


def refused_to_ask_again(root: Path, code: int, out: io.StringIO, kept: dict) -> None:
    """Nothing written by approve: it says the backlog changed since the question, and the late proposal still waits."""
    assert code == 1 and "ask again" in out.getvalue(), out.getvalue()
    assert (root / EPIC).read_bytes() == kept["epic"]
    text = (root / EPIC).read_text()
    start = text.index("### E2-F1-01 · ")
    assert LATE in [a.fields for a in ba.parse(text[start : text.index("\n### ", start)])]


def test_a_proposal_written_while_the_question_is_open_is_never_applied(tmp_path):
    """covers: E11-F11-07/AC-2"""
    root = project(tmp_path)
    seen, kept, out = [], {}, io.StringIO()
    late = approval_route.Yes(ask=lambda q: seen.append(q) or late_kept(root, kept) or True, now=lambda: NOW)
    code = approve_amendment.approve(root, ["E2-F1-01"], late, out=out)
    assert LATE["title"] not in seen[0]  # the product owner never saw it
    assert not unseen_applied(root), "a proposal the product owner never saw was applied with their yes"
    refused_to_ask_again(root, code, out, kept)


def test_a_proposal_written_before_the_signed_answer_is_never_applied(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-2"""
    root = project(tmp_path, trust=True)
    kept, out = {}, io.StringIO()
    signing(monkeypatch, meanwhile=lambda: late_kept(root, kept))
    code = approve_amendment.approve(root, ["E2-F1-01"], terminal(False), out=out)
    assert not unseen_applied(root), "a proposal the signature never covered was applied with the signed yes"
    refused_to_ask_again(root, code, out, kept)


def test_a_proposal_written_after_the_waiting_ones_are_read_is_never_applied(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-2 (the seam: after the proposals the question shows are read, before it is put)"""
    root = project(tmp_path)
    read = approve_amendment.ba.waiting

    def then_late(*args, **kwargs):
        waits = read(*args, **kwargs)
        propose_late(root)
        return waits

    monkeypatch.setattr(approve_amendment.ba, "waiting", then_late)
    seen = []
    approve_amendment.approve(root, ["E2-F1-01"], terminal(True, seen), out=io.StringIO())
    assert LATE["title"] not in seen[0]  # the product owner never saw it
    assert not unseen_applied(root), "a proposal the product owner never saw was applied with their yes"
