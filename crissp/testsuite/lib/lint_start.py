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
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline_limits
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


class Writer(NamedTuple):
    """A lint step, the folder it lints, the part of the folder's baseline it holds, and what writes that part: it
    takes the flag (--baseline: whole; --take-in: the rules a newer crissp brings)."""

    step: dict
    folder: Path
    part: str
    write: Callable[[str], int]


def writers(root: Path, env: dict, tools: dict) -> list[Writer]:
    """Each lint step's writer: frontend_lint ("files"; tools run and which), or the ruff_check step itself
    ("functions"; tools shell: its step with CRISSP_LINT_BASELINE writes or takes in, lib/ruff_hold.py start)."""

    def frontend(step: dict, args: list[str]) -> Callable[[str], int]:
        lint = partial(frontend_lint.main, env=env, run=tools["run"], which=tools["which"], cwd=root / step["dir"])
        return lambda flag: lint([flag, *args])

    ruff_env = env | RUFF_ENV | {"CRISSP_PYTHON": env.get("CRISSP_PYTHON") or sys.executable}

    def backend(step: dict, folder: Path) -> Callable[[str], int]:
        return lambda _flag: tools["shell"](["bash", "-c", step["run"]], cwd=folder, env=ruff_env)

    return [Writer(step, folder, "files", frontend(step, args)) for step, args, folder in lint_steps(root)] + [
        Writer(step, folder, "functions", backend(step, folder)) for step, folder in ruff_steps(root)
    ]


def pending(root: Path) -> list[str]:
    """The folders of lint steps without their part of the baseline."""
    have = lint_ratchet.load(root)
    parts = [(f, "files") for _, _, f in lint_steps(root)] + [(f, "functions") for _, f in ruff_steps(root)]
    keys = [(lint_ratchet.key_of(f, root), name) for f, name in parts]
    return [key for key, name in keys if lint_ratchet.part(have, key, name) is None]


def untaken(root: Path) -> list[str]:
    """E11-F1-06: the frontend folders whose baseline was written before the rules this crissp brings; E12-F1-06: and
    the folders with a part taken at looser limits than crissp's now."""
    have, hard = lint_ratchet.load(root), baseline_limits.held(root)
    parts = [(f, "files") for _, _, f in lint_steps(root)] + [(f, "functions") for _, f in ruff_steps(root)]
    keys = [(lint_ratchet.key_of(f, root), name) for f, name in parts]
    return list(dict.fromkeys(key for key, name in keys if _takes_in(have, key, name, hard)))


def _takes_in(folders: dict, key: str, part: str, hard: dict[str, int]) -> bool:
    """A part a newer crissp brings something to: its rules (the files part), or stricter limits (either part)."""
    rules = part == "files" and bool(lint_ratchet.untaken(folders, key))
    return rules or lint_ratchet.limits_untaken(folders, key, part, hard)


def shell(argv: list[str], cwd: Path, env: dict) -> int:
    """A ruff_check step's command; one that cannot start (no bash on PATH) has failed, said like any other."""
    try:
        return subprocess.call(argv, cwd=cwd, env=env)
    except OSError as e:
        print(f"crissp lint: {argv[0]} could not start: {e.strerror}")
        return 127


SAID = {
    "--baseline": (
        "the lint baseline of {key}",
        "no baseline for {key} yet; crissp lint --baseline writes it once the lint can run",
    ),
    "--take-in": (
        "what a newer crissp brings, into the lint baseline of {key}",
        "nothing taken into {key} yet; crissp "
        "repair --yes takes the rules in once the lint can run and the rest is held",
    ),
}


def action(root: Path, key: str, part: str, redo: bool) -> str | None:
    """What a writer does now: --baseline (none yet, or redo), --take-in (written before the rules crissp brings, or
    taken at looser limits than crissp's now), or None. A redo takes the part and its record of the limits out first."""
    folders = lint_ratchet.load(root)
    if lint_ratchet.part(folders, key, part) is None:
        return "--baseline"
    if redo:
        lint_ratchet.put(root, key, part, None)
        lint_ratchet.record_limits(root, key, part, None)
        return "--baseline"
    return "--take-in" if _takes_in(folders, key, part, baseline_limits.held(root)) else None


def start(root: Path, env: dict, redo: bool = False, **tools) -> int:
    """Write the baseline of every lint step that has none (redo: of every one), and take the rules crissp brings into
    one written before them. 1 when one failed. tools: run and which for the frontend's lint (frontend_lint.call,
    shutil.which), shell for a ruff_check step (shell())."""
    root = root.resolve()
    tool_env = {k: v for k, v in env.items() if k != "CRISSP_STAGED"} | {"CRISSP_ROOT": str(root)}
    tools = {"run": frontend_lint.call, "which": shutil.which, "shell": shell} | tools
    failed = 0
    for writer in writers(root, tool_env, tools):
        key = lint_ratchet.key_of(writer.folder, root)
        flag = action(root, key, writer.part, redo)
        if flag is None:
            continue
        doing, undone = (text.format(key=key) for text in SAID[flag])
        print(f"crissp lint: {writer.step['label']}: {doing}")
        if writer.write(flag) != 0:
            print(f"crissp lint: {undone}")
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
