"""Separate the grader from the worker (F-179): the release certificate moves only on a clean run.

A clean run tests a fresh checkout of the commit (a git worktree in a temporary folder), never the working tree an
agent works in: a file it did not commit, a local conftest, a result it wrote itself count for nothing. In CI the
checkout is fresh already (CI=true), and the run is there.

    checkout(root)     the fresh checkout of HEAD: crissp's results folder and the node_modules the working tree has
                       installed (git-ignored, never code) linked in, so a step needs no npm install; what was linked
                       is said, and the certificate names it. Never a .venv (F-200): its scripts name the working
                       tree's path (setup makes it anew, which it cannot over a link), and an install into it (an
                       editable one) would write into the working tree; the checkout makes its own
    environment(root, env)
                       what the steps get (F-200): the developer's environment without the working tree's venv
                       (VIRTUAL_ENV, UV_PROJECT_ENVIRONMENT, its bin on PATH), and the PATH completed with the usual
                       places of a developer's tools that exist (/usr/local/bin: docker on a Mac), for a crissp started
                       from an app with a short PATH
    bring_back(root, wt)
                       the files the run wrote in the checkout that the project keeps (a baseline the run raised), into
                       the working tree, to commit
    remove(root, wt)   the checkout gone again
    run_clean(root, step)
                       step(folder, env) in a clean checkout (or in place on CI, env as it is), the checkout always
                       removed; (its result, what it says about where it ran)

What it does not stop: an agent with a shell on this machine can still write the certificate file itself. The grader no
agent reaches is CI on the pushed commit, with branch protection (README, Guardrails for AI agents). Standard library
only.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RESULTS = "crissp/testsuite/results"
DEPENDENCIES = ("node_modules",)  # F-200: never a venv, the checkout makes its own
# F-200: where a developer's tools are, added to the end of a PATH that lacks them (a crissp started from an app)
PLACES = (
    "/usr/local/bin",
    "/opt/homebrew/bin",
    "/opt/homebrew/sbin",
    "/Applications/Docker.app/Contents/Resources/bin",
    "~/.docker/bin",
    "~/.local/bin",
    "/usr/bin",
    "/bin",
    "/usr/sbin",
    "/sbin",
)
# the working tree's venv, as the shell that started crissp had it activated
LEAKS = ("VIRTUAL_ENV", "VIRTUAL_ENV_PROMPT", "UV_PROJECT_ENVIRONMENT", "CONDA_PREFIX", "PYTHONHOME")


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


def on_ci(env: dict) -> bool:
    return str(env.get("CI", "")).lower() in ("1", "true", "yes")


def dependencies(root: Path) -> list[str]:
    """The git-ignored dependency folders the working tree has installed, by their path in the project."""
    done = _git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "--directory", "-z")
    names = [n.rstrip("/") for n in done.stdout.split("\0") if n] if done.returncode == 0 else []
    return sorted(n for n in names if Path(n).name in DEPENDENCIES and (root / n).is_dir())


def checkout(root: Path) -> tuple[Path, list[str]]:
    """A fresh checkout of HEAD, with the results folder and the installed dependencies linked in."""
    wt = Path(tempfile.mkdtemp(prefix="crissp-clean-")).resolve()  # one spelling of it (/var is /private/var)
    done = _git(root, "worktree", "add", "--detach", "--force", str(wt), "HEAD")
    if done.returncode != 0:
        shutil.rmtree(wt, ignore_errors=True)
        raise RuntimeError(f"no clean checkout of HEAD: {done.stderr.strip()}")
    (root / RESULTS).mkdir(parents=True, exist_ok=True)
    linked = []
    for rel in [RESULTS, *dependencies(root)]:
        here = wt / rel
        if here.exists() or here.is_symlink():
            continue
        here.parent.mkdir(parents=True, exist_ok=True)
        here.symlink_to((root / rel).resolve(), target_is_directory=True)
        if rel != RESULTS:
            linked.append(rel)
    return wt, linked


def bring_back(root: Path, wt: Path) -> list[str]:
    """The project's files the run changed or wrote in the checkout (a raised baseline), copied into the working tree."""
    done = _git(wt, "status", "--porcelain", "-z", "--untracked-files=all")
    back = []
    for entry in (e for e in done.stdout.split("\0") if e):
        rel = entry[3:]
        src = wt / rel
        if src.is_symlink() or not src.is_file():
            continue
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, root / rel)
        back.append(rel)
    return sorted(back)


def remove(root: Path, wt: Path) -> None:
    _git(root, "worktree", "remove", "--force", str(wt))
    shutil.rmtree(wt, ignore_errors=True)
    _git(root, "worktree", "prune")


def _inside(folder: str, root: Path) -> bool:
    return Path(folder).resolve().is_relative_to(root.resolve())


def environment(root: Path, env: dict) -> dict:
    """F-200: the developer's environment for a clean checkout's steps: without the working tree's venv, the PATH
    completed with the places of a developer's tools that exist; the engine's own Python named before the PATH
    changes."""
    out = {k: v for k, v in env.items() if k not in LEAKS}
    out["CRISSP_PYTHON"] = env.get("CRISSP_PYTHON") or sys.executable
    home = env.get("HOME") or str(Path.home())
    path = [p for p in str(env.get("PATH") or "").split(os.pathsep) if p and not _inside(p, root)]
    for place in PLACES:
        place = home + place[1:] if place.startswith("~") else place
        if place not in path and Path(place).is_dir():
            path.append(place)
    out["PATH"] = os.pathsep.join(path)
    return out


def run_clean(root: Path, step, env: dict | None = None) -> tuple[int, str]:
    """step(folder, env) -> exit code, in a fresh checkout of HEAD (on CI: in place); (the code, where it ran)."""
    env = dict(os.environ if env is None else env)
    if on_ci(env):
        return step(root, env), "ci"
    wt, linked = checkout(root)
    try:
        code = step(wt, environment(root, env))
        bring_back(root, wt)
    finally:
        remove(root, wt)
    return code, "clean checkout" + (f" (installed from the working tree: {', '.join(linked)})" if linked else "")
