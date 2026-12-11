"""F-179: the grader is separate from the worker. The certificate moves only on a run of a fresh checkout of the
commit (or on CI): what an agent left uncommitted in the working tree counts for nothing."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import clean
import setup_plan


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

    def step(folder: Path, env: dict) -> int:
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
    def boom(folder: Path, env: dict) -> int:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        clean.run_clean(repo, boom, env={})
    assert len(git(repo, "worktree", "list").splitlines()) == 1


def test_on_ci_the_checkout_is_fresh_already(repo):
    assert clean.run_clean(repo, lambda folder, env: 3 if folder == repo else 0, env={"CI": "true"}) == (3, "ci")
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


# F-200: the clean checkout runs a project's steps as the developer's shell would, in venvs of its own, and never
# writes into the working tree. A stand-in project: never real docker, never a real install from the network.


@pytest.fixture
def backend(repo):
    """The working tree's own app/backend/.venv (git-ignored), its scripts naming the working tree's path."""
    (repo / ".gitignore").write_text("node_modules/\n.venv/\ncrissp/testsuite/results/\n")
    (repo / "app/backend").mkdir(parents=True)
    (repo / "app/backend/requirements-dev.txt").write_text("\n")
    venv = repo / "app/backend/.venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin/python").symlink_to(sys.executable)
    (venv / "bin/pip").write_text(f"#!{venv}/bin/python\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "backend")
    return venv


def test_the_checkout_makes_its_own_venvs_and_leaves_the_working_trees_alone(repo, backend):

    before = sorted(p.relative_to(backend) for p in backend.rglob("*"))
    conf = {"setup": {"venvs": ["app/backend"], "npm": [], "needs": []}}
    seen = {}

    def runner(argv, cwd, **kw):
        if argv[1:3] == ["-m", "venv"]:  # a real venv: it must be the checkout's own
            return subprocess.run(argv, cwd=cwd, check=False, **kw)
        site = Path(argv[0]).parent.parent / "lib/site-packages"  # pip install -e: a .pth naming the checkout
        site.mkdir(parents=True, exist_ok=True)
        (site / "__editable__.pth").write_text(str(cwd) + "\n")
        return subprocess.CompletedProcess(argv, 0)

    def step(folder: Path, env: dict) -> int:
        seen["linked"] = (folder / "app/backend/.venv").is_symlink()
        seen["plan"] = setup_plan.plan(folder, conf, which=lambda c: "/bin/" + c)
        with open(os.devnull, "w") as quiet:
            return setup_plan.apply(
                folder, conf, setup_plan.Machine(runner=runner, which=lambda c: "/bin/" + c, out=quiet, err=quiet)
            )

    code, where = clean.run_clean(repo, step, env={})
    assert code == 0, "setup could not make the checkout's own app/backend/.venv"
    assert not seen["linked"] and seen["plan"] == ["venv app/backend missing"]
    assert "app/backend/.venv" not in where
    assert sorted(p.relative_to(backend) for p in backend.rglob("*")) == before  # no .pth in the working tree's venv


def test_the_steps_get_the_developers_path_and_no_venv_of_the_working_tree(repo, tmp_path, monkeypatch):
    local = tmp_path / "usr-local-bin"  # stands in for /usr/local/bin, where docker is on a Mac
    local.mkdir()
    monkeypatch.setattr(clean, "PLACES", (str(local), "~/.docker/bin", str(tmp_path / "not-here"), "/bin"))
    (tmp_path / "home/.docker/bin").mkdir(parents=True)
    env = {
        "PATH": os.pathsep.join([str(repo / "app/backend/.venv/bin"), "/usr/bin", "", "/bin"]),
        "HOME": str(tmp_path / "home"),
        "VIRTUAL_ENV": str(repo / "app/backend/.venv"),
        "UV_PROJECT_ENVIRONMENT": str(repo / "app/backend/.venv"),
        "KEEP": "1",
    }
    seen = {}

    def step(folder: Path, given: dict) -> int:
        seen.update(given)
        return 0

    clean.run_clean(repo, step, env=env)
    assert seen["PATH"].split(os.pathsep) == ["/usr/bin", "/bin", str(local), str(tmp_path / "home/.docker/bin")]
    assert "VIRTUAL_ENV" not in seen and "UV_PROJECT_ENVIRONMENT" not in seen and seen["KEEP"] == "1"
    assert seen["CRISSP_PYTHON"] == sys.executable  # the engine's own Python, found before the PATH changed
    seen.clear()
    clean.run_clean(repo, step, env={**env, "CI": "true"})
    assert seen["VIRTUAL_ENV"] == env["VIRTUAL_ENV"]  # on CI the checkout is the project: as it is
    assert clean.environment(repo, {"CRISSP_PYTHON": "/given/python"})["CRISSP_PYTHON"] == "/given/python"
    assert clean.environment(repo, {})["PATH"].split(os.pathsep)[0] == str(local)  # no HOME: ~ is the user's
