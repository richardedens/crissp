"""E11-F10-01: the lint step runs the refactor tools' TypeScript tests (frontend-lint/refactor/tests/*.test.mjs) with
node --test and the kit's real TypeScript, and is red when one fails or cannot run (lint/refactor_tests.py)."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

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


GIT_VIEW = {"GIT_DIR": "/repo/.git", "GIT_INDEX_FILE": "/repo/.git/index", "GIT_WORK_TREE": "/repo"}


def test_the_tests_run_without_gits_environment(tmp_path):
    """covers: E11-F11-01/AC-2 (F-217, F-223). The hook sets GIT_DIR and GIT_INDEX_FILE; the refactor tools' tests read
    their own fixtures, never the commit, so node gets none of git's variables and everything else."""
    env, node = _env(tmp_path) | {"PATH": "/usr/bin:/bin"} | GIT_VIEW, Node()
    assert refactor_tests.main(env, run=node, which=BOTH, tests=_tests(tmp_path)) == 0
    ((_, given),) = node.calls
    assert not [name for name in given if name.startswith("GIT_")]
    assert {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path)}.items() <= given.items()


CANARY_TEST = """import { test } from "node:test";
import { execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

test("a test that makes a repository of its own", () => {
  const dir = mkdtempSync(join(tmpdir(), "crissp-canary-"));
  execFileSync("git", ["init", "-q"], { cwd: dir });
  writeFileSync(join(dir, "a.txt"), "a");
  execFileSync("git", ["add", "a.txt"], { cwd: dir });
});
"""


def _canary(tmp_path: Path) -> Path:
    """A real repository with a commit: what a hook's GIT_DIR and GIT_INDEX_FILE point at."""
    repo = tmp_path / "canary"
    repo.mkdir()
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c"]):
        (repo / "a.txt").write_text("a")
        subprocess.run(["git", *args], cwd=repo, env=clean, check=True)
    return repo


def _snapshot(repo: Path) -> dict[str, bytes]:
    return {name: (repo / ".git" / name).read_bytes() for name in ("config", "HEAD", "index")}


@pytest.mark.skipif(not (shutil.which("node") and shutil.which("git")), reason="needs the real node and git")
def test_a_test_that_runs_git_under_the_hook_leaves_the_repository_alone(tmp_path):
    """covers: E11-F11-01/AC-1 (F-217). Real node, real git: a test runs git init and git add in a folder of its own
    while the hook's GIT_DIR and GIT_INDEX_FILE point at a real repository; that repository stays byte-identical."""
    repo, tests = _canary(tmp_path), tmp_path / "tests"
    tests.mkdir()
    (tests / "canary.test.mjs").write_text(CANARY_TEST)
    before = _snapshot(repo)
    hook_env = {"GIT_DIR": str(repo / ".git"), "GIT_INDEX_FILE": str(repo / ".git" / "index")}
    env = _env(tmp_path) | {"PATH": os.environ["PATH"]} | hook_env
    assert refactor_tests.main(env, run=subprocess.call, which=shutil.which, tests=tests) == 0
    assert _snapshot(repo) == before
