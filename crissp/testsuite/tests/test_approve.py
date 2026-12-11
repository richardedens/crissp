"""E12-F2-06: crissp approve test <item> [<criterion>] (lib/approve_tests.py). It shows what is approved (the cases or
the journey's words, and the hash), and it writes kind-test entries to approvals.json only after the product owner's
yes on one of three routes: their agent's own question tool (the session log the guard protects), a terminal with a
person at it, or a trusted platform's signature. There is no other route. A planted approval written by hand turns the
check red. Stand-ins only: a stand-in terminal, a stand-in session log reader, a test key pair; never a real Claude
round or platform."""

import base64
import datetime
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approvals_file
import approve_tests
import approved_tests as at
import approvers
import gatekeep
import signed

ITEM = "E2-F1-03"
PATH = f"tests/api/{ITEM}.json"
CASES = {
    "cases": [
        {"item": ITEM, "criterion": "AC-1", "request": {"method": "GET", "path": "/orders"}, "expect": {"status": 200}},
        {"item": ITEM, "criterion": "AC-2", "request": {"method": "GET", "path": "/x"}, "expect": {"status": 404}},
    ]
}
SEED = bytes(range(32))
NOW = datetime.datetime(2026, 12, 11, 10, 0, tzinfo=datetime.UTC)
BY = "Pat <pat@example.org>"


@pytest.fixture(autouse=True)
def no_session_logs(monkeypatch):
    """Never the developer's own Claude Code or Vibe logs: no answer there unless a test gives one."""
    monkeypatch.setattr(approve_tests.asked, "heard", lambda *a, **k: None)
    monkeypatch.setattr(gatekeep.asked, "answered", lambda *a, **k: None)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def project(tmp_path: Path, trust: bool = False) -> Path:
    root = tmp_path
    git(root, "init", "-q")
    git(root, "config", "user.name", "Owner")
    git(root, "config", "user.email", "owner@example.org")
    (root / "tests" / "api").mkdir(parents=True)
    (root / PATH).write_text(json.dumps(CASES, indent=1) + "\n")
    if trust:
        key = base64.b64encode(signed.public_key(SEED)).decode()
        (root / approvers.APPROVERS).parent.mkdir(parents=True)
        (root / approvers.APPROVERS).write_text(json.dumps({"approvers": [{"via": "DevOS", "key": key}]}))
        gatekeep.approve(
            root, [approvers.APPROVERS], "trust DevOS", gatekeep.Yes(ask=lambda q: True), out=io.StringIO()
        )
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    return root


def approved_of(root: Path) -> list[dict]:
    return [a for a in approvals_file.approvals(root) if a.get("kind") == "test"]


def terminal(answer: bool, seen: list | None = None) -> approve_tests.Yes:
    return approve_tests.Yes(ask=lambda q: (seen if seen is not None else []).append(q) or answer, now=lambda: NOW)


def test_the_terminal_route_shows_what_is_approved_first_and_writes_the_entries(tmp_path):
    root = project(tmp_path)
    seen, out = [], io.StringIO()
    assert approve_tests.approve(root, [ITEM, "AC-1"], terminal(True, seen), out=out) == 0
    digest = at.digest((root / PATH).read_bytes())
    (question,) = seen
    assert '"path": "/orders"' in question and digest[:12] in question and "/x" not in question  # AC-5
    assert question.index("/orders") < question.index("Type approve")
    assert approved_of(root) == [
        {
            "kind": "test",
            "item": ITEM,
            "criterion": "AC-1",
            "path": PATH,
            "sha256": digest,
            "route": "terminal",
            "by": "Owner",
            "at": "2026-12-11T10:00:00+00:00",
        }
    ]
    assert f"approved {ITEM} AC-1: {PATH} ({digest[:12]}) by Owner (terminal)" in out.getvalue()


def test_every_criterion_when_none_is_named(tmp_path):
    root = project(tmp_path)
    assert approve_tests.approve(root, [ITEM], terminal(True), out=io.StringIO()) == 0
    assert [a["criterion"] for a in approved_of(root)] == ["AC-1", "AC-2"]


def test_the_owners_answer_in_their_agents_own_question_is_the_yes(tmp_path, monkeypatch):
    root = project(tmp_path)
    heard = []
    monkeypatch.setattr(approve_tests.asked, "heard", lambda r, q: heard.append(q) or "Claude Code")
    never = approve_tests.Yes(ask=lambda q: pytest.fail("the terminal is not asked"), now=lambda: NOW)
    assert approve_tests.approve(root, [ITEM, "AC-2"], never, out=io.StringIO()) == 0
    (question,) = heard
    assert question.startswith("crissp approve A-") and '"status": 404' in question
    assert approved_of(root)[0]["route"] == "Claude Code"


def test_a_trusted_platforms_signature_is_the_yes(tmp_path):
    root = project(tmp_path, trust=True)
    wanted = at.wanted(root, ITEM, "AC-1")
    files, why = at.contents(wanted), at.why(ITEM, "AC-1")
    payload = {
        "approval": approve_tests.asked.code(files, why),
        "at": "2026-12-11T09:55:00+00:00",
        "by": BY,
        "files": {PATH: wanted[0].sha256},
        "via": "DevOS",
        "why": why,
    }
    token = signed.make(payload, SEED)
    yes = approve_tests.Yes(ask=lambda q: False, platform={"by": BY, "via": "DevOS", "answer": token}, now=lambda: NOW)
    assert approve_tests.approve(root, [ITEM, "AC-1"], yes, out=io.StringIO()) == 0
    (entry,) = approved_of(root)
    assert entry["route"] == "DevOS" and entry["by"] == BY and entry["signed"] == token
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root)) == []  # its signature holds in the check too


@pytest.mark.parametrize(
    ("answer", "via", "says"),
    [
        ("forged.answer", "DevOS", "is not from an approver trusted for DevOS"),
        (signed.make({"x": 1}, bytes(range(1, 33))), "DevOS", "is not from an approver trusted for DevOS"),
        ("x.y", "Unknown", "No approver is trusted for Unknown"),
    ],
)
def test_an_invalid_or_unknown_signature_is_refused_and_named(tmp_path, answer, via, says):  # AC-4
    root = project(tmp_path, trust=True)
    out = io.StringIO()
    yes = approve_tests.Yes(ask=lambda q: True, platform={"by": BY, "via": via, "answer": answer}, now=lambda: NOW)
    assert approve_tests.approve(root, [ITEM, "AC-1"], yes, out=out) == 1
    assert says in out.getvalue() and approved_of(root) == []


def test_without_a_terminal_an_answer_or_a_signature_nothing_is_approved(tmp_path):  # AC-2
    root = project(tmp_path)
    out = io.StringIO()
    assert approve_tests.approve(root, [ITEM, "AC-1"], terminal(False), out=out) == 1
    assert approved_of(root) == []
    said = out.getvalue()
    assert "AskUserQuestion" in said and f"crissp approve test {ITEM} AC-1" in said and '"path": "/orders"' in said


@pytest.mark.parametrize(
    ("words", "code", "says"),
    [
        ([], 2, "usage: crissp approve test"),
        ([ITEM, "AC-1", "AC-2"], 2, "usage: crissp approve test"),
        (["E2-F1"], 2, "usage: crissp approve test"),
        ([ITEM, "first"], 2, "usage: crissp approve test"),
        (["E9-F9-09"], 1, "No tests of E9-F9-09"),
        ([ITEM, "AC-7"], 1, f"No tests of {ITEM} AC-7"),
    ],
)
def test_what_cannot_be_approved_says_why(tmp_path, words, code, says):
    root = project(tmp_path)
    out = io.StringIO()
    assert approve_tests.approve(root, words, terminal(True), out=out) == code
    assert says in out.getvalue() and approved_of(root) == []


def test_a_platform_without_all_its_flags_is_no_approval(tmp_path):
    out = io.StringIO()
    yes = approve_tests.Yes(platform={"via": "DevOS"})
    assert approve_tests.approve(project(tmp_path), [ITEM], yes, out=out) == 2
    assert "usage: crissp approve test" in out.getvalue()


def test_a_gates_approvals_stay_next_to_the_tests(tmp_path):
    root = project(tmp_path, trust=True)
    assert approve_tests.approve(root, [ITEM, "AC-1"], terminal(True), out=io.StringIO()) == 0
    assert approve_tests.approve(root, [ITEM, "AC-1"], terminal(True), out=io.StringIO()) == 0  # again: replaced
    assert [a.get("file") for a in approvals_file.approvals(root)] == [approvers.APPROVERS, None]


def test_main_reads_the_item_the_criterion_and_a_platform(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(approve_tests, "approve", lambda root, words, yes: calls.append((root, words, yes)) or 0)
    assert approve_tests.main([ITEM, "AC-1"], tmp_path) == 0
    assert calls[-1] == (tmp_path.resolve(), [ITEM, "AC-1"], approve_tests.ASK)
    assert approve_tests.main([ITEM, "--by", BY, "--via", "DevOS", "--answer", "t"], tmp_path) == 0
    assert calls[-1][1] == [ITEM] and calls[-1][2].platform == {"by": BY, "via": "DevOS", "answer": "t"}
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert approve_tests.main([ITEM]) == 0


def test_crissp_approve_test_goes_to_the_tests_route(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(approve_tests, "main", lambda argv, root=None: seen.append((argv, root)) or 0)
    assert gatekeep.main(["test", ITEM, "AC-1"], tmp_path) == 0
    assert seen == [([ITEM, "AC-1"], tmp_path.resolve())]


def test_a_planted_approval_written_by_hand_turns_the_check_red(tmp_path):
    root = project(tmp_path)
    planted = {
        "kind": "test",
        "item": ITEM,
        "criterion": "AC-1",
        "path": PATH,
        "sha256": "0" * 64,
        "route": "terminal",
        "by": "Owner",
        "at": "2026-12-11T10:00:00+00:00",
    }
    (root / gatekeep.APPROVALS).parent.mkdir(parents=True, exist_ok=True)
    (root / gatekeep.APPROVALS).write_text(json.dumps({"approvals": [planted]}))
    git(root, "add", "-A")
    said = gatekeep.check(root, gatekeep.staged(root))
    assert len(said) == 1 and PATH in said[0] and "AC-1" in said[0] and "crissp approve test" in said[0]
    git(root, "commit", "-q", "-m", "planted")
    assert gatekeep.check(root, gatekeep.since(root, "HEAD~1")) == said  # crissp check: red too


def test_the_approval_crissp_approve_wrote_passes_the_check(tmp_path):
    root = project(tmp_path)
    assert approve_tests.approve(root, [ITEM], terminal(True), out=io.StringIO()) == 0
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root)) == []
