"""The lint before every commit (F-50): git runs .githooks/pre-commit, which runs this for the project.

    crissp hook                              what .githooks/pre-commit calls (the project's pinned crissp)
    python3 crissp/testsuite/lib/hook.py     the same, in the framework's own checkout

It runs the project's lint steps (crissp/testsuite/suites.json): the step `lint` and every step whose key ends in
`-lint` (backend-lint, frontend-lint, python-lint …) that is there now (`when`), each in its folder with lib/steps.sh
and the pinned tools at hand, as a run does. Only what is staged (F-154): a part's step with nothing staged in its
folder is skipped, and crissp's lint helpers (frontend_lint, ruff_check) lint the staged files only (CRISSP_STAGED).
crissp check and CI still lint everything. First (F-171 to F-173, lib/guards.py): crissp's own files unchanged, the
project's one Python everywhere, every image pinned by digest from an allowed registry; then the one table of the
commit's rules (lib/commit_rules.py, E11-F11-02, as crissp check runs it): no gate loosened without the product owner
(F-176; not in crissp's own checkout, held by its own review), each staged function within crissp's limits or simpler
than it was (E11-F2-01, lib/touch.py), and changed code a test reaches, a test apart from its code (AI-SDLC-014,
lib/test_first.py; no test is run here). Every refusal is said together, and any of them stops the commit.
It writes no results: the checks still run every step. A red lint stops
the commit; skipping it (--no-verify) gets nothing past crissp check and CI, which run the same.

The hook is on when the repository's core.hooksPath is .githooks. crissp init and crissp repair set it (turn_on), but
only where it switches nothing off: not over a core.hooksPath of the project's own, nor over hooks in .git/hooks.
"""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import commit_rules  # E11-F11-02: the one table of the commit's rules (gatekeep, touch, test first), as check runs it
import guards  # F-171 to F-173: what an agent may not change on its own
import project

ENGINE = Path(__file__).resolve().parent
touch = commit_rules.touch  # E11-F2-01: the judge of each staged function (its lizard is what tests stand in for)

TEMPLATE = ENGINE.parents[1] / "template"  # .githooks/pre-commit is the template's githooks/pre-commit
TOOLS = ENGINE.parent / "requirements.txt"
HELPERS = ENGINE / "steps.sh"
HOOKS = ".githooks"


def is_lint(key: str) -> bool:
    return key == "lint" or key.endswith("-lint")


def lint_steps(root: Path) -> list[dict]:
    return [s for s in project.steps(project.load(root), root) if is_lint(s["key"])]


def staged(root: Path) -> list[str] | None:
    """The paths staged for the commit (added, copied, changed, renamed), relative to the project; None without git."""
    done = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR", "-z")
    if done is None or done.returncode != 0:
        return None
    return [p for p in done.stdout.split("\0") if p]


def _touches(step: dict, paths: list[str]) -> bool:
    """A step in the project's root lints anything; a part's step only what is staged inside its folder."""
    folder = step["dir"].strip("/")
    return folder in ("", ".") or any(p.startswith(folder + "/") for p in paths)


def run(root: Path, env: dict, runner=subprocess.run) -> int:
    """Each lint step, its output straight to the terminal; 1 when one is red or the configuration is broken.

    F-154: only what is staged. The steps get the staged paths in a file CRISSP_STAGED names (crissp's lint helpers
    read it: frontend_lint, ruff_check), and a part's step with nothing staged in its folder is skipped."""
    try:
        steps = lint_steps(root)
    except project.ConfigError as e:
        print(f"crissp hook: {e}")
        return 1
    held = guards.commit_problems(root, ENGINE.parents[1]) + commit_rules.staged(root).refused  # every one, together
    if held:
        print("crissp hook: NOT COMMITTED. The project's rules say no (an agent: this is for you):")
        for line in held:
            print(f"  - {line}")
        print("crissp hook: fix them (crissp/testsuite/suites.json sets them); the full run checks them too.")
        return 1
    if not steps:
        print("crissp hook: no lint steps in crissp/testsuite/suites.json (lint, *-lint): nothing to lint.")
        return 0
    paths = staged(root)
    if paths == []:
        print("crissp hook: nothing staged to lint.")
        return 0
    with tempfile.TemporaryDirectory(prefix="crissp-hook-") as tmp:
        extra = {}
        if paths is not None:
            listed = Path(tmp) / "staged"
            listed.write_text("".join(p + "\n" for p in paths), encoding="utf-8")
            extra["CRISSP_STAGED"] = str(listed)
        red = _each(root, steps, paths, {**env, **extra}, runner=runner)
    if red:
        print(
            f"crissp hook: not committed, the lint is red ({', '.join(red)}). Fix the code it names (a suppression "
            "comment does nothing: crissp's tools ignore it). Skipping the hook gets nothing past: crissp check and "
            "CI run the same lint and stay red."
        )
        return 1
    return 0


def _each(root: Path, steps: list[dict], paths: list[str] | None, env: dict, *, runner) -> list[str]:
    red = []
    for step in steps:
        if paths is not None and not _touches(step, paths):
            print(f"crissp hook: {step['label']} skipped: nothing staged in {step['dir']}")
            continue
        done = runner(
            ["bash", "-c", step["run"]],
            cwd=root / step["dir"],
            check=False,
            env={
                **env,
                "CRISSP_ROOT": str(root),
                "STEP": step["key"],
                "TOOLS": str(TOOLS),
                "BASH_ENV": str(HELPERS),
                "CRISSP_PYTHON": env.get("CRISSP_PYTHON") or sys.executable,  # F-186: the helpers run on this Python
            },
        )
        status = "passed" if done.returncode == 0 else "failed"
        print(f"crissp hook: {step['label']} {status}")
        if status == "failed":
            red.append(step["label"])
    return red


def _git(root: Path, *args: str) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    except OSError:  # no git at all
        return None


def state(root: Path) -> str:
    """no-git | on | other (core.hooksPath of its own) | local-hooks (.git/hooks has hooks) | off."""
    inside = _git(root, "rev-parse", "--git-dir")
    if inside is None or inside.returncode != 0:
        return "no-git"
    path = _git(root, "config", "--get", "core.hooksPath").stdout.strip()
    if path:
        return "on" if path.rstrip("/") == HOOKS else "other"
    hooks = (root / inside.stdout.strip()) / "hooks"
    if hooks.is_dir() and any(p.is_file() and p.suffix != ".sample" for p in hooks.iterdir()):
        return "local-hooks"
    return "off"


def hooks_path(root: Path) -> str:
    return _git(root, "config", "--get", "core.hooksPath").stdout.strip()


def turn_on(root: Path) -> None:
    _git(root, "config", "core.hooksPath", HOOKS)


def needs(root: Path) -> str:
    """What a person has to do for the hook to run, or "" (said by init and repair, never done)."""
    now = state(root)
    if now == "other":
        return (
            f"core.hooksPath is {hooks_path(root)}: crissp's lint hook ({HOOKS}/pre-commit) does not run; call it "
            f"from your own pre-commit, or set core.hooksPath {HOOKS}"
        )
    if now == "local-hooks":
        return (
            f".git/hooks has hooks of its own: core.hooksPath {HOOKS} would switch them off; move them to "
            f"{HOOKS}/, then crissp repair --yes turns the lint hook on"
        )
    return ""


def main(argv: list[str], env: dict) -> int:
    if argv:
        print("usage: crissp hook   (git runs it before every commit: .githooks/pre-commit)")
        return 2
    return run(Path(env.get("CRISSP_ROOT") or os.getcwd()).resolve(), env)


if __name__ == "__main__":  # pragma: no cover — run by .githooks/pre-commit (crissp hook); main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
