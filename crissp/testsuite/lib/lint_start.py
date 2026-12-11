"""The lint switched on without effort (F-155, E11-F1-02): every frontend_lint and ruff_check step gets its baseline.

    crissp lint --baseline                          (re)write the baseline of every lint step, no paths needed
    python3 crissp/testsuite/lib/lint_start.py [--redo]

crissp repair --yes and crissp init write the baseline of each frontend_lint step, and of each ruff_check step whose
folder is there, that has none yet (start()), so a project that already has code is green from the first run and its
findings only go down from there (lib/lint_ratchet.py per file, lib/ruff_hold.py per function: crissp's limits for
readable code find the knots a backend already has). --redo (crissp lint --baseline) writes every one again from what
the lint finds now: an honest reset, said, never done by a run. Each step runs as its suites.json says (its folder,
--react-compiler; a ruff_check step as its command, with CRISSP_LINT_BASELINE).
Exit 0: every baseline is there; 1: one could not be written (the lint could not run: npm, the network); 2: arguments.
"""

import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Callable
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frontend_lint
import lint_ratchet
import project

LIB = Path(__file__).resolve().parent
# a ruff_check step run as lib/run.py runs it, writing its folder's baseline (lib/steps.sh, lib/ruff_hold.py start)
RUFF_ENV = {
    "BASH_ENV": str(LIB / "steps.sh"),
    "TOOLS": str(LIB.parent / "requirements.txt"),
    "CRISSP_LINT_BASELINE": "1",
}


def _steps(root: Path) -> list[dict]:
    try:
        return project.steps(project.load(root), root)
    except project.ConfigError:
        return []  # crissp repair says what is wrong with suites.json


def lint_steps(root: Path) -> list[tuple[dict, list[str], Path]]:
    """Each frontend_lint step that is there now: the step, its arguments and the folder it lints."""
    out = []
    for step in _steps(root):
        words = shlex.split(step["run"])
        if words[:1] != ["frontend_lint"]:
            continue
        args = words[1:]
        folders = [a for a in args if not a.startswith("-")]
        out.append((step, args, (root / step["dir"] / (folders[0] if folders else "")).resolve()))
    return out


def ruff_steps(root: Path) -> list[tuple[dict, Path]]:
    """Each ruff_check step whose folder is there: the step and its folder (ruff_check lints where it runs)."""
    found = [(step, (root / step["dir"]).resolve()) for step in _steps(root)]
    return [(s, folder) for s, folder in found if shlex.split(s["run"])[:1] == ["ruff_check"] and folder.is_dir()]


def writers(root: Path, env: dict, tools: dict) -> list[tuple[dict, Path, str, Callable[[], int]]]:
    """Each lint step with the part of its folder's baseline it holds and what writes it: frontend_lint --baseline
    ("files"; tools run and which), or the ruff_check step itself ("functions"; tools shell)."""
    frontend = [
        (
            step,
            folder,
            "files",
            partial(
                frontend_lint.main,
                ["--baseline", *args],
                env,
                run=tools["run"],
                which=tools["which"],
                cwd=root / step["dir"],
            ),
        )
        for step, args, folder in lint_steps(root)
    ]
    ruff_env = env | RUFF_ENV | {"CRISSP_PYTHON": env.get("CRISSP_PYTHON") or sys.executable}
    backend = [
        (step, folder, "functions", partial(tools["shell"], ["bash", "-c", step["run"]], cwd=folder, env=ruff_env))
        for step, folder in ruff_steps(root)
    ]
    return frontend + backend


def pending(root: Path) -> list[str]:
    """The folders of lint steps without their part of the baseline."""
    have = lint_ratchet.load(root)
    parts = [(f, "files") for _, _, f in lint_steps(root)] + [(f, "functions") for _, f in ruff_steps(root)]
    keys = [(lint_ratchet.key_of(f, root), name) for f, name in parts]
    return [key for key, name in keys if lint_ratchet.part(have, key, name) is None]


def shell(argv: list[str], cwd: Path, env: dict) -> int:
    """A ruff_check step's command; one that cannot start (no bash on PATH) has failed, said like any other."""
    try:
        return subprocess.call(argv, cwd=cwd, env=env)
    except OSError as e:
        print(f"crissp lint: {argv[0]} could not start: {e.strerror}")
        return 127


def start(root: Path, env: dict, redo: bool = False, **tools) -> int:
    """Write the baseline of every lint step that has none (redo: of every one). 1 when one failed. tools: run and
    which for the frontend's lint (frontend_lint.call, shutil.which), shell for a ruff_check step (shell())."""
    root = root.resolve()
    tool_env = {k: v for k, v in env.items() if k != "CRISSP_STAGED"} | {"CRISSP_ROOT": str(root)}
    tools = {"run": frontend_lint.call, "which": shutil.which, "shell": shell} | tools
    failed = 0
    for step, folder, name, write in writers(root, tool_env, tools):
        key = lint_ratchet.key_of(folder, root)
        there = lint_ratchet.part(lint_ratchet.load(root), key, name) is not None
        if there and not redo:
            continue
        if there:
            lint_ratchet.put(root, key, name, None)
        print(f"crissp lint: {step['label']}: the lint baseline of {key}")
        if write() != 0:
            print(f"crissp lint: no baseline for {key} yet; crissp lint --baseline writes it once the lint can run")
            failed += 1
    return 1 if failed else 0


def main(argv: list[str], env: dict) -> int:
    if argv not in ([], ["--redo"]):
        print("usage: lint_start.py [--redo]   (crissp lint --baseline)")
        return 2
    root = Path(env.get("CRISSP_ROOT") or os.getcwd())
    if not lint_steps(root) and not ruff_steps(root):
        print(
            "crissp lint: no frontend_lint or ruff_check step here (crissp/testsuite/suites.json): no baseline to write"
        )
        return 0
    return start(root, env, redo=argv == ["--redo"])


if __name__ == "__main__":  # pragma: no cover — run by crissp lint --baseline; main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
