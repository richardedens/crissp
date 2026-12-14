"""The refactor tools' TypeScript side, tested with the real, pinned TypeScript (E11-F10-01): every
frontend-lint/refactor/tests/*.test.mjs, run by node --test with the frontend-lint kit installed into crissp's cache
(CRISSP_KIT), as lib/refactor_node.py runs the scripts. lint.sh runs it; a failing test turns the lint step red.
The tests run without git's environment (F-217, F-223): the commit hook sets GIT_DIR and GIT_INDEX_FILE, and a test
that runs git in a folder of its own would otherwise write into the repository being committed. The tests read their
own fixtures, never the commit.
Dev-only: never in the package.

Exit 0: every test passed; 1: one failed, or Node.js or the kit is missing.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import refactor_node

TESTS = refactor_node.SCRIPTS / "tests"


def without_git(env: dict) -> dict:
    """The environment without git's own variables (GIT_DIR, GIT_INDEX_FILE, GIT_WORK_TREE …)."""
    return {name: value for name, value in env.items() if not name.startswith("GIT_")}


def main(env: dict, run=subprocess.call, which=shutil.which, tests: Path = TESTS) -> int:
    found = sorted(tests.glob("*.test.mjs"))
    node = which("node")
    try:
        if node is None:
            raise LookupError(refactor_node.NODE)
        where = refactor_node.kit(env, refactor_node.Tools(which=which))
    except LookupError as e:
        print(f"FAILED: the refactor tools' tests cannot run: {e}")
        return 1
    tested = without_git(env) | {"CRISSP_KIT": str(where)}
    if run([node, "--test", "--test-reporter=dot", *map(str, found)], env=tested) != 0:
        print("FAILED: the refactor tools' TypeScript side (frontend-lint/refactor/tests)")
        return 1
    print(f"ok: the refactor tools' TypeScript side, {len(found)} test files with the kit's TypeScript")
    return 0


if __name__ == "__main__":  # pragma: no cover — run by lint.sh; main() is tested
    sys.exit(main(dict(os.environ)))
