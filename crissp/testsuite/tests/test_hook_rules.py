"""The commit hook runs the guards, then the one table of the commit's rules (lib/hook.py run, lib/commit_rules.py,
E11-F11-02): every refusal collected and said together, changed code that no test reaches refused as AI-SDLC-014, and
no test ever run (red first is crissp check's)."""

import importlib
import json
import sys
from pathlib import Path

import pytest
from first_kit import ORDERS, commit, files, refusal, shop
from gitrepo import git
from lizard_kit import planted

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import hook
import test_first

STAND_IN = "STAND-IN-01: app/backend/shop/orders.py::total: refused by the stand-in. Do what it says."
LINT = [{"key": "lint", "label": "Lint", "dir": ".", "run": "echo lint-ran"}]
ENV = {"PATH": "/usr/bin:/bin"}


@pytest.fixture(autouse=True)
def no_real_lizard(monkeypatch):
    monkeypatch.setattr(hook.touch, "run_lizard", planted(lambda files: {p: [] for p in files}))


@pytest.fixture
def project(tmp_path):
    """The shop, with a lint step and its one Python (3.15); a function no test reaches, committed."""
    root = tmp_path / "project"
    shop(root)
    conf = {"product": "Shop", "python": "3.15", "steps": LINT, "audit": {"quality": {"paths": ["app"]}}}
    files(root, {"crissp/testsuite/suites.json": json.dumps(conf), ".python-version": "3.15\n"})
    files(root, {"app/backend/shop/stock.py": "def left(a):\n    return a\n"})
    commit(root)
    return root


def said(capfd) -> list[str]:
    return [line.strip().removeprefix("- ") for line in capfd.readouterr().out.splitlines()]


def test_the_hook_refuses_changed_code_no_test_reaches_with_the_guards_refusals_together(project, capfd):
    """covers: E11-F11-02/AC-6"""
    files(project, {"app/backend/shop/stock.py": "def left(a):\n    return a - 1\n", ".python-version": "3.13\n"})
    git(project, "add", "-A")
    assert hook.run(project, env=ENV) == 1
    lines = said(capfd)
    assert any(refusal(line, "app/backend/shop/stock.py::left") for line in lines), lines
    assert any(".python-version: '3.13', the project's Python is 3.15" in line for line in lines), lines
    assert "lint-ran" not in lines


def test_the_hook_runs_the_one_table_a_stand_in_rule_refuses(project, capfd, monkeypatch):
    """covers: E11-F11-02/AC-9"""
    commit_rules = importlib.import_module("commit_rules")
    refuse = commit_rules.Rule(name="stand-in", check=lambda *a, **k: [STAND_IN], engine_too=True, kind="refuse")
    monkeypatch.setattr(commit_rules, "STAGED", (refuse,))
    files(project, {"app/backend/shop/orders.py": ORDERS.replace("1", "2")})
    git(project, "add", "-A")
    assert hook.run(project, env=ENV) == 1
    assert STAND_IN in said(capfd)


def test_the_hook_never_runs_a_test(project, monkeypatch):
    """covers: E11-F11-02/AC-6 (red first is crissp check's, never the hook's)"""
    ran = []
    monkeypatch.setattr(test_first, "red_first", lambda *a, **k: ran.append(a) or [])
    files(project, {"app/backend/tests/test_more.py": "def test_more():\n    assert 1\n"})
    git(project, "add", "-A")
    hook.run(project, env=ENV)
    assert ran == []
