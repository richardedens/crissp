"""E12-F2-06: where the product owner's yes comes from (lib/approval_route.py), the one route for a gate and a test
alike: a platform the project trusts and its signature, else their agent's own question (read from the session log the
guard protects), else a terminal with a person at it. Nothing else is a yes. Stand-ins only: a stand-in terminal, a
stand-in listener for the session log, a test key pair."""

import base64
import datetime
import io
import json
import os
import pty
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approval_route as route
import approvals_file
import approvers
import asked
import signed

SEED = bytes(range(32))
NOW = datetime.datetime(2026, 12, 11, 10, 0, tzinfo=datetime.UTC)
FILES = [("tests/api/E2-F1-03.json", b'{"cases": []}\n')]
WHY = "the tests of E2-F1-03 AC-1"


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def trusting(tmp_path: Path) -> Path:
    """A project whose committed approvers.json trusts DevOS's key, approved by the owner at their terminal."""
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Owner")
    git(tmp_path, "config", "user.email", "owner@example.org")
    trust = json.dumps({"approvers": [{"via": "DevOS", "key": base64.b64encode(signed.public_key(SEED)).decode()}]})
    (tmp_path / approvers.APPROVERS).parent.mkdir(parents=True)
    (tmp_path / approvers.APPROVERS).write_text(trust)
    entry = {"file": approvers.APPROVERS, "sha256": approvals_file.sha(trust.encode()), "why": "trust", "by": "Owner"}
    approvals_file.write(tmp_path, lambda a: True, [entry])
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "trust DevOS")
    return tmp_path


def asking(root: Path, heard=None) -> route.Asking:
    return route.Asking(root, FILES, WHY, "the question?", "crissp approve test E2-F1-03 AC-1", lambda: heard)


def answer(**over) -> str:
    payload = {
        "approval": asked.code(FILES, WHY),
        "at": "2026-12-11T09:55:00+00:00",
        "by": "Pat <pat@example.org>",
        "files": {FILES[0][0]: approvals_file.sha(FILES[0][1])},
        "via": "DevOS",
        "why": WHY,
    } | over
    return signed.make(payload, SEED)


def platform(token: str, via: str = "DevOS") -> route.Yes:
    return route.Yes(
        ask=lambda q: pytest.fail("no terminal"),
        platform={"by": "Pat <pat@example.org>", "via": via, "answer": token},
        now=lambda: NOW,
    )


def test_a_trusted_platforms_signature_is_a_yes(tmp_path):
    root = trusting(tmp_path)
    token = answer()
    said = route.said(asking(root, heard="Claude Code"), platform(token), io.StringIO())
    assert said == approvals_file.Said("DevOS", "Pat <pat@example.org>", "2026-12-11T09:55:00+00:00", token)


@pytest.mark.parametrize(
    ("token", "via", "says"),
    [
        ("not.signed", "DevOS", "is not from an approver trusted for DevOS"),
        (signed.make({"x": 1}, bytes(range(1, 33))), "DevOS", "is not from an approver trusted for DevOS"),
        (None, "Elsewhere", "No approver is trusted for Elsewhere"),
    ],
)
def test_an_invalid_or_unknown_signature_is_refused_with_why(tmp_path, token, via, says):
    root = trusting(tmp_path)
    out = io.StringIO()
    assert route.said(asking(root), platform(token or answer(via=via), via), out) is None
    assert out.getvalue().startswith("Not approved: ") and says in out.getvalue()


def test_the_owners_answer_in_their_agents_own_question_is_a_yes(tmp_path):
    yes = route.Yes(ask=lambda q: pytest.fail("the terminal is not asked"), now=lambda: NOW)
    said = route.said(asking(tmp_path, heard="Mistral Vibe"), yes, io.StringIO())
    assert said is not None and said.route == "Mistral Vibe" and said.at == "2026-12-11T10:00:00+00:00"


def test_a_terminal_with_a_person_at_it_is_a_yes(tmp_path):
    asked_q = []
    yes = route.Yes(ask=lambda q: asked_q.append(q) or True, now=lambda: NOW)
    said = route.said(asking(tmp_path), yes, io.StringIO())
    assert said is not None and said.route == "terminal" and said.signed == ""
    assert asked_q == ["the question?\nType approve: "]


def test_no_terminal_no_answer_and_no_signature_is_no_yes(tmp_path):
    out = io.StringIO()
    assert route.said(asking(tmp_path), route.Yes(ask=lambda q: False), out) is None
    said = out.getvalue()
    assert "the question?" in said and "AskUserQuestion" in said and "crissp approve test E2-F1-03 AC-1" in said


def test_the_time_keeps_a_given_zone_and_else_takes_this_machines():
    assert route.stamp(lambda: NOW) == "2026-12-11T10:00:00+00:00"
    naive = route.stamp(lambda: datetime.datetime(2026, 12, 11, 10, 0))
    assert naive.startswith("2026-12-11T10:00:00") and len(naive) == 25


def test_the_yes_comes_from_the_terminal_itself():
    assert route.tty_yes("? ", opener=lambda *a, **k: io.StringIO("approve\n"))
    assert not route.tty_yes("? ", opener=lambda *a, **k: io.StringIO("yes\n"))

    def no_tty(*a, **k):
        raise OSError("Device not configured")

    err = io.StringIO()
    assert not route.tty_yes("? ", opener=no_tty, err=err)
    assert "no terminal" in err.getvalue() and "Device not configured" in err.getvalue()


def test_tty_yes_reads_approve_from_a_real_terminal():
    master, slave = pty.openpty()
    try:
        os.write(master, b"approve\n")
        assert route.tty_yes("Type approve: ", err=io.StringIO(), path=os.ttyname(slave))
    finally:
        os.close(master)
        os.close(slave)


def test_who_is_the_git_name_else_the_user(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("USER", "someone")
    assert route.who(tmp_path) == "someone"
    monkeypatch.delenv("USER")
    assert route.who(tmp_path) == "the product owner"
