"""crissp's own JavaScript and CSS, linted with the ESLint and stylelint pinned here and held by the lint ratchet
(E11-F1-03). Dev-only: never in the package.

    own_lint.py [--baseline]      (lint.sh runs it; --baseline writes the ratchet's entry once, as the limits came)

lint.sh lists the files (lint.sh --list js|css). The findings are judged by lib/lint_ratchet.py, with this repository
as the folder ("."): what crissp's own code had when the limits came is held, a new or a changed file is clean, and the
baseline only goes down (crissp/testsuite/lint-baseline.json). A disable comment does nothing (--no-inline-config,
--ignore-disables). Exit 0: nothing blocks; 1: a finding blocks or a tool could not run; 2: wrong arguments.
"""

import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import frontend_lint
import lint_ratchet

HERE = Path(__file__).resolve().parent
KEY = "."  # the folder these files are linted in: the repository itself
KINDS = {"eslint": "js", "stylelint": "css"}  # what lint.sh --list names for each tool


def commands() -> dict[str, list[str]]:
    """The two tools as lint.sh installs them here, with this folder's configs."""
    bin_ = HERE / "node_modules" / ".bin"
    return {
        "eslint": [str(bin_ / "eslint"), "--config", str(HERE / "eslint.config.js"), "--no-inline-config"],
        "stylelint": [str(bin_ / "stylelint"), "--config", str(HERE / "stylelint.config.mjs"), "--ignore-disables"],
    }


def listed(kind: str, root: Path) -> list[str]:
    """The tracked files lint.sh lints for a kind (js or css)."""
    done = subprocess.run(
        ["bash", str(HERE / "lint.sh"), "--list", kind],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "CRISSP_ROOT": str(root)},
    )
    return done.stdout.split()


def main(argv: list[str], env: dict, run=frontend_lint.call, files=listed) -> int:
    if argv not in ([], ["--baseline"]):
        print("usage: own_lint.py [--baseline]")
        return 2
    root = Path(env.get("CRISSP_ROOT") or HERE.parents[2]).resolve()
    findings, problems = [], []
    for tool, command in commands().items():
        found, why = frontend_lint.lint(tool, command, root, files(KINDS[tool], root), run=run, env=env)
        findings += found
        problems += why
    folders = lint_ratchet.load(root)
    target = frontend_lint.Target(root, root, KEY)
    if argv:
        return frontend_lint.write_baseline(target, folders, findings, problems)
    complete = not env.get("CRISSP_STAGED")
    if complete and frontend_lint.stricter_now(target, folders):  # E12-F1-06: crissp's limits came down: take in once
        return frontend_lint.take_in(target, findings, problems)
    verdict = frontend_lint.Verdict(*lint_ratchet.judge(root, findings, folders.get(KEY), complete=complete))
    return frontend_lint.report(target, folders, verdict, problems)


if __name__ == "__main__":  # pragma: no cover — run by lint.sh; main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
