"""F-179: the grader is separate from the worker. The certificate moves only on a run of a fresh checkout of the
commit (or on CI): what an agent left uncommitted in the working tree counts for nothing."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import clean


def git(root: Path, *args: str) -> str:
    env = {
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.org",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.org",
        "HOME": str(root),
        "PATH": "/usr/bin:/bin",
    }
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True, env=env).stdout


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "shop"
    (root / "app/frontend/node_modules/x").mkdir(parents=True)
    (root / "app/frontend/src.js").write_text("ok\n")
    (root / "crissp/testsuite").mkdir(parents=True)
    (root / "crissp/testsuite/coverage-baseline.json").write_text("{}\n")
    (root / ".gitignore").write_text("node_modules/\ncrissp/testsuite/results/\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "one")
    return root


def test_the_run_sees_the_commit_not_what_was_left_uncommitted(repo):
    (repo / "app/frontend/src.js").write_text("faked\n")  # an agent's edit, never committed
    (repo / "conftest.py").write_text("# a local trick\n")
    seen = {}

    def step(folder: Path) -> int:
        seen["src"] = (folder / "app/frontend/src.js").read_text()
        seen["conftest"] = (folder / "conftest.py").exists()
        seen["deps"] = (folder / "app/frontend/node_modules/x").is_dir()
        (folder / "crissp/testsuite/results/steps.json").write_text("{}")  # the results are the working tree's
        (folder / "crissp/testsuite/coverage-baseline.json").write_text('{"raised": 1}\n')  # a baseline the run raised
        seen["folder"] = folder
        return 0

    code, where = clean.run_clean(repo, step, env={})
    assert code == 0 and seen["src"] == "ok\n" and not seen["conftest"] and seen["deps"]
    assert where == "clean checkout (installed from the working tree: app/frontend/node_modules)"
    assert (repo / "crissp/testsuite/results/steps.json").read_text() == "{}"
    assert (repo / "crissp/testsuite/coverage-baseline.json").read_text() == '{"raised": 1}\n'  # brought back
    assert not seen["folder"].exists() and "shop" in git(repo, "worktree", "list")  # the checkout is gone
    assert len(git(repo, "worktree", "list").splitlines()) == 1


def test_the_checkout_is_removed_when_the_run_breaks(repo):
    def boom(folder: Path) -> int:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        clean.run_clean(repo, boom, env={})
    assert len(git(repo, "worktree", "list").splitlines()) == 1


def test_on_ci_the_checkout_is_fresh_already(repo):
    assert clean.run_clean(repo, lambda folder: 3 if folder == repo else 0, env={"CI": "true"}) == (3, "ci")
    assert clean.on_ci({"CI": "1"}) and not clean.on_ci({"CI": "false"}) and not clean.on_ci({})


def test_without_a_commit_there_is_no_clean_checkout(tmp_path):
    git(tmp_path, "init", "-q")
    with pytest.raises(RuntimeError, match="no clean checkout of HEAD"):
        clean.checkout(tmp_path)
    assert clean.dependencies(tmp_path / "none") == []


def test_a_folder_the_commit_has_itself_is_never_linked_over(repo):
    (repo / "crissp/testsuite/results").mkdir()
    (repo / "crissp/testsuite/results/keep").write_text("x")
    wt, linked = clean.checkout(repo)
    try:
        (wt / "crissp/testsuite/results").unlink()
        (wt / "crissp/testsuite/results").mkdir()
        assert clean.bring_back(repo, wt) == []  # a result folder of the checkout's own is not the project's
    finally:
        clean.remove(repo, wt)
    assert linked == ["app/frontend/node_modules"]


def test_a_dependency_folder_the_checkout_has_is_its_own(repo, monkeypatch):
    monkeypatch.setattr(clean, "dependencies", lambda root: ["app/frontend"])  # committed: the checkout has it
    wt, linked = clean.checkout(repo)
    try:
        assert linked == [] and not (wt / "app/frontend").is_symlink()
    finally:
        clean.remove(repo, wt)
