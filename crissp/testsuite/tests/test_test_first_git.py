"""Test first under the commit hook, and what it may not trust (E11-F11-02, from review F-228): git's environment never
reaches its worktrees or its test runs (a canary repository under the hook's GIT_DIR and GIT_INDEX_FILE), an approval
holds only for its path and its content, and a file laid into the base's worktree never lands outside it."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from first_kit import FEE, ORDERS, TEST_ORDERS, commit, files, shop, venv
from gitrepo import git

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import approved_tests
import gatekeep
import test_first
import test_first_judge
import test_first_run

CANARY = """import os
import subprocess
import tempfile

from shop.orders import fee


def test_fee_in_a_repository_of_its_own():
    folder = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-q"], cwd=folder, check=True)
    with open(os.path.join(folder, "a.txt"), "w") as f:
        f.write("a")
    subprocess.run(["git", "add", "a.txt"], cwd=folder, check=True)
    assert fee() == 5
"""
PRICE = "export const price = (a) => a + 1;\n"
CART = "export const cart = (a) => a;\n"


def _snapshot(root: Path) -> dict[str, bytes]:
    return {name: (root / ".git" / name).read_bytes() for name in ("index", "config", "HEAD")}


def _staged(root: Path) -> list[str]:
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    asked = ["git", "diff", "--cached", "--name-only"]
    return subprocess.run(asked, cwd=root, env=clean, capture_output=True, text=True, check=True).stdout.split()


@pytest.fixture
def hooked(tmp_path, monkeypatch):
    """A project whose last commit adds a test that runs git in a folder of its own, a code change and a README
    staged for the next commit, and git's environment as the commit hook sets it; (root, base)."""
    root = tmp_path / "project"
    shop(root)
    venv(root / "app/backend", tmp_path / "python.log")
    front = {"app/frontend/package.json": "{}", "app/frontend/src/price.ts": PRICE, "app/frontend/src/cart.ts": CART}
    files(root, front)
    files(root, {"app/frontend/src/price.test.ts": 'import { price } from "./price";\nit("adds", () => {});\n'})
    base = commit(root)
    files(root, {"app/backend/shop/orders.py": ORDERS + FEE, "app/backend/tests/test_canary.py": CANARY})
    commit(root)
    files(root, {"README.md": "# shop\n", "app/frontend/src/cart.ts": CART.replace("a;", "a + 1;")})
    git(root, "add", "README.md", "app/frontend/src/cart.ts")
    monkeypatch.setattr(test_first.refactor_covered, "tests_for", lambda tree, rel: [])  # no node: nothing reached
    monkeypatch.setenv("GIT_DIR", str(root / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(root / ".git" / "index"))
    return root, base


def test_under_the_hooks_git_environment_the_repository_is_left_byte_identical(hooked):
    """covers: E11-F11-02/AC-10 (F-228: a worktree made under the hook wrote the hook's index; a test's git ran into
    the repository being committed)"""
    root, base = hooked
    before = _snapshot(root)
    test_first.structural(root, gatekeep.staged(root))
    assert _snapshot(root) == before, "structural changed the repository's index, config or HEAD"
    test_first.red_first(root, base)
    assert _snapshot(root) == before, "red_first changed the repository's index, config or HEAD"
    assert _staged(root) == ["README.md", "app/frontend/src/cart.ts"]


def _expectations_changed(root: Path, approval: dict) -> list[str]:
    """The code and its test's expectations changed together, with this approval in approvals.json."""
    new = TEST_ORDERS.replace("== 2", "== 3")
    files(
        root,
        {
            "app/backend/shop/orders.py": ORDERS.replace("a + 1", "a + 2"),
            "app/backend/tests/test_orders.py": new,
            "crissp/testsuite/approvals.json": json.dumps({"approvals": [{"kind": "test", **approval}]}),
        },
    )
    git(root, "add", "-A")
    said = test_first.structural(root, gatekeep.staged(root))
    return [line for line in said if "app/backend/tests/test_orders.py::test_total" in line and "expectations" in line]


NEW = TEST_ORDERS.replace("== 2", "== 3").encode()


def test_an_approval_of_another_path_or_other_content_does_not_excuse_a_changed_test(tmp_path):
    """covers: E11-F11-02/AC-11"""
    root = tmp_path / "project"
    shop(root)
    mine = "app/backend/tests/test_orders.py"
    other_path = {"path": "app/backend/tests/test_other.py", "sha256": approved_tests.digest(NEW)}
    other_content = {"path": mine, "sha256": approved_tests.digest(b"def test_total():\n    assert True\n")}
    assert _expectations_changed(root, other_path), "an approval of another path excused it"
    assert _expectations_changed(root, other_content), "an approval of other content excused it"
    assert _expectations_changed(root, {"path": mine, "sha256": approved_tests.digest(NEW)}) == []  # its own: excused


def _recorded(asked: list) -> test_first_run.Runners:
    """Runners that only write down what they were asked to run or collect."""
    return test_first_run.Runners(
        pytest=lambda folder, runner, nodes: asked.append(("pytest", nodes)) or {},
        collect=lambda folder, runner, nodes: asked.append(("collect", nodes)) or set(),
    )


def test_a_file_laid_into_the_base_worktree_through_a_symlink_out_of_it_is_refused(tmp_path):
    """covers: E11-F11-02/AC-12 (the base holds a symlinked folder whose target is outside the worktree)"""
    root, outside = tmp_path / "project", tmp_path / "outside"
    outside.mkdir()
    shop(root)
    venv(root / "app/backend", tmp_path / "python.log")
    (root / "app/backend/tests/link").symlink_to(outside, target_is_directory=True)
    base = commit(root)
    (root / "app/backend/tests/link").unlink()
    files(root, {"app/backend/tests/link/test_new.py": "def test_new():\n    assert 1\n"})
    commit(root)
    asked = []
    said = test_first.red_first(root, base, _recorded(asked))
    assert list(outside.iterdir()) == [], "a file was written outside the base's worktree"
    assert test_first_judge.Lines(base).outside("app/backend/tests/link/test_new.py") in said, said
    assert asked == [], "the cases of a file that could not be laid in were run"


def test_a_test_file_laid_over_a_symlink_out_of_the_base_worktree_is_refused(tmp_path):
    """covers: E11-F11-02/AC-12 (the base holds the test's path as a symlink to a file outside the worktree)"""
    root, outside = tmp_path / "project", tmp_path / "outside"
    outside.mkdir()
    shop(root)
    venv(root / "app/backend", tmp_path / "python.log")
    (root / "app/backend/tests/test_new.py").symlink_to(outside / "test_new.py")
    base = commit(root)
    (root / "app/backend/tests/test_new.py").unlink()
    files(root, {"app/backend/tests/test_new.py": "def test_new():\n    assert 1\n"})
    commit(root)
    asked = []
    said = test_first.red_first(root, base, _recorded(asked))
    assert list(outside.iterdir()) == [], "a file was written outside the base's worktree"
    assert said == [test_first_judge.Lines(base).outside("app/backend/tests/test_new.py")], said
    assert asked == [], "the cases of a file that could not be laid in were run"
