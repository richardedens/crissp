"""E11-F10-01: the lint step runs the refactor tools' TypeScript tests (frontend-lint/refactor/tests/*.test.mjs) with
node --test and the kit's real TypeScript, and is red when one fails or cannot run (lint/refactor_tests.py)."""

import sys
from pathlib import Path

TESTSUITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTSUITE / "lib"))
sys.path.insert(0, str(TESTSUITE / "lint"))

import frontend_lint
import refactor_node
import refactor_tests


def _env(tmp_path: Path, installed: bool = True) -> dict:
    env = {"CRISSP_CACHE": str(tmp_path / "cache"), "HOME": str(tmp_path)}
    if installed:
        where = frontend_lint.place(env)
        where.mkdir(parents=True)
        (where / frontend_lint.DONE).write_text("")
    return env


def _tests(tmp_path: Path) -> Path:
    folder = tmp_path / "tests"
    folder.mkdir()
    for name in ("b.test.mjs", "a.test.mjs", "fixture.tsx"):
        (folder / name).write_text("")
    return folder


class Node:
    """A stand-in for subprocess.call: what node was asked, and its exit code."""

    def __init__(self, code: int = 0):
        self.code, self.calls = code, []

    def __call__(self, argv, env):
        self.calls.append((argv, env))
        return self.code


BOTH = {"node": "/n", "npm": "/m"}.get


def test_every_test_file_runs_with_the_kits_typescript(tmp_path, capsys):
    """covers: E11-F10-01/AC-4"""
    env, node, folder = _env(tmp_path), Node(), _tests(tmp_path)
    assert refactor_tests.main(env, run=node, which=BOTH, tests=folder) == 0
    ((argv, given),) = node.calls
    assert argv == ["/n", "--test", "--test-reporter=dot", str(folder / "a.test.mjs"), str(folder / "b.test.mjs")]
    assert given["CRISSP_KIT"] == str(frontend_lint.place(env))
    assert "ok: the refactor tools' TypeScript side, 2 test files" in capsys.readouterr().out


def test_a_failing_test_is_red(tmp_path, capsys):
    """covers: E11-F10-01/AC-4"""
    assert refactor_tests.main(_env(tmp_path), run=Node(1), which=BOTH, tests=_tests(tmp_path)) == 1
    assert "FAILED: the refactor tools' TypeScript side" in capsys.readouterr().out


def test_without_node_or_npm_it_is_red_and_says_why(tmp_path, capsys):
    """covers: E11-F10-01/AC-4"""
    for which in ({"npm": "/m"}.get, {"node": "/n"}.get):
        node = Node()
        assert refactor_tests.main(_env(tmp_path, installed=False), run=node, which=which, tests=tmp_path) == 1
        assert refactor_node.NODE in capsys.readouterr().out and node.calls == []


def test_the_real_tests_are_there():
    """covers: E11-F10-01/AC-4"""
    assert (refactor_tests.TESTS / "ts.test.mjs").is_file()
