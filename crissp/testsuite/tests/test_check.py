"""crissp check and the one table of the commit's rules (lib/check.py, E11-F11-02): say_loosened runs the table on the
changes since the last green commit, the run runs red first and is red on what it refuses, and --plan runs no test."""

import importlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from first_kit import commit, files, refusal, shop
from gitrepo import git
from lizard_kit import planted
from test_check_scripts import _check, product

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import test_first

STAND_IN = "STAND-IN-01: app/backend/shop/orders.py::total: refused by the stand-in. Do what it says."
NEVER_RED = (
    "AI-SDLC-014: app/backend/tests/test_more.py::test_more: was never red. Make it fail without the change (red "
    "first), or drop it."
)


@pytest.fixture
def check(monkeypatch):
    """lib/check.py with red first stood in (its calls written down, its lines NEVER_RED), loaded after the stand-in
    so that however it reaches red_first it gets this one; never a real lizard, a clean checkout or a
    certificate."""
    ran = []
    monkeypatch.setattr(test_first, "red_first", lambda *a, **k: ran.append((*a, *k.values())) or [NEVER_RED])
    monkeypatch.delitem(sys.modules, "commit_rules", raising=False)
    module = _check()
    monkeypatch.setattr(module.touch, "run_lizard", planted(lambda files: {p: [] for p in files}))
    monkeypatch.setattr(module.clean, "run_clean", lambda root, step, env=None: (0, "stand-in"))
    monkeypatch.setattr(module.release, "advance", lambda *a, **k: [])  # the certificate would move
    module.ran = ran
    return module


def ok(argv, **kwargs) -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(argv, 0, "", "")


@pytest.fixture
def green(tmp_path):
    """A product with a green state (results/release.json) and a commit since that adds a test; (root, since)."""
    root = product(tmp_path)
    git(root, "init", "-q")
    since = commit(root)
    files(root, {"crissp/testsuite/results/release.json": json.dumps({"commit": since})})
    files(root, {"app/backend/tests/test_more.py": "def test_more():\n    assert 1\n"})
    commit(root)
    return root, since


def test_say_loosened_refuses_code_no_test_reaches_since_the_last_green_commit(tmp_path, check):
    """covers: E11-F11-02/AC-6"""
    root = tmp_path / "project"
    shop(root)
    files(root, {"app/backend/shop/stock.py": "def left(a):\n    return a\n"})
    since = commit(root)
    files(root, {"app/backend/shop/stock.py": "def left(a):\n    return a - 1\n"})
    commit(root)
    said = check.say_loosened(root, since, io.StringIO())
    assert any(refusal(line, "app/backend/shop/stock.py::left") for line in said), said


def test_say_loosened_runs_the_one_table_a_stand_in_rule_refuses(tmp_path, check, monkeypatch):
    """covers: E11-F11-02/AC-9"""
    commit_rules = importlib.import_module("commit_rules")
    refuse = commit_rules.Rule(name="stand-in", check=lambda *a, **k: [STAND_IN], engine_too=True, kind="refuse")
    monkeypatch.setattr(commit_rules, "STAGED", (refuse,))
    root = tmp_path / "project"
    since = shop(root)
    files(root, {"app/backend/shop/orders.py": "def total(a):\n    return a + 2\n"})
    commit(root)
    assert STAND_IN in check.say_loosened(root, since, io.StringIO())


def test_the_run_refuses_what_red_first_names_and_is_not_green(green, check):
    """covers: E11-F11-02/AC-6 (the AC-1 and AC-3 cases: red first's lines keep check red)"""
    root, since = green
    out = io.StringIO()
    code = check.changed(root, False, run=ok, out=out, err=io.StringIO())
    assert check.ran, "crissp check never ran red first"
    assert since in check.ran[0] and Path(check.ran[0][0]) == root
    assert code == 1 and NEVER_RED in out.getvalue() and check.NOT_GREEN in out.getvalue()


def test_the_plan_runs_no_test(green, check):
    """covers: E11-F11-02/AC-7"""
    root, _ = green
    ran = []
    check.changed(root, True, run=lambda argv, **k: ran.append(argv) or ok(argv), out=io.StringIO(), err=io.StringIO())
    assert check.ran == [] and ran == []


NOTE = "STAND-IN-02: app/backend/shop/orders.py::total: a note to review. Look at it."


def _table(monkeypatch, *rules):
    """The one table stood in by these (kind, line) rules."""
    commit_rules = importlib.import_module("commit_rules")
    table = tuple(
        commit_rules.Rule(name=f"stand-in {kind}", check=lambda *a, line=line, **k: [line], engine_too=True, kind=kind)
        for kind, line in rules
    )
    monkeypatch.setattr(commit_rules, "STAGED", table)


def test_say_loosened_shows_a_review_rules_note_after_the_refusals_and_never_as_a_refusal(green, check, monkeypatch):
    """covers: E11-F11-02 (Verdict(refused, notes): a review rule's line is a note check shows, not a refusal)"""
    _table(monkeypatch, ("review", NOTE), ("refuse", STAND_IN))
    root, since = green
    out = io.StringIO()
    refused = check.say_loosened(root, since, out)
    said = out.getvalue()
    assert refused == [STAND_IN]
    assert f"  · {NOTE}" in said and f"  ✗ {NOTE}" not in said
    assert said.index(STAND_IN) < said.index(NOTE)


def test_a_note_alone_leaves_the_check_green(green, check, monkeypatch):
    """covers: E11-F11-02 (a review rule's note is shown, and stops neither --plan nor the run)"""
    _table(monkeypatch, ("review", NOTE))
    monkeypatch.setattr(test_first, "red_first", lambda *a, **k: [])
    root, _ = green
    for plan_only in (True, False):
        out = io.StringIO()
        code = check.changed(root, plan_only, run=ok, out=out, err=io.StringIO())
        assert code == 0 and f"  · {NOTE}" in out.getvalue(), (plan_only, out.getvalue())
