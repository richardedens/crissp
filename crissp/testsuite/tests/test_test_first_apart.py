"""Tests apart from the code, judged per commit (lib/test_first.py rule 3, E11-F11-02 AC-16): crissp check judges each
commit since the last green one on its own, so a test changed in a commit of its own, with none of the code it reaches,
is apart and passes, even when a later commit of the range changes that code; a test changed in the same commit as the
code it reaches is refused, wherever that commit sits in the range; the commit hook, which judges one commit (what is
staged), is unchanged. Real git repositories (first_kit.shop); never a real lizard."""

import io
import sys
from pathlib import Path

import pytest
from first_kit import ORDERS, TEST_ORDERS, commit, files, shop
from gitrepo import git
from lizard_kit import planted
from test_check_scripts import _check

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import commit_rules
import gatekeep
import test_first_commits
import touch

TEST = "app/backend/tests/test_orders.py"
CODE = "app/backend/shop/orders.py"
NEW_TEST = TEST_ORDERS.replace("== 2", "== 3")
NEW_CODE = ORDERS.replace("a + 1", "a + 2")
TOGETHER = (
    "app/backend/tests/test_orders.py::test_total: its expectations changed together with the code it reaches "
    "(app/backend/shop/orders.py): change a test apart from the code (in a commit of its own, red against the code), "
    "or have the product owner approve its new content."
)


STOCK = "def left(a):\n    return a - 1\n"
TEST_STOCK = "from shop.stock import left\n\n\ndef test_left():\n    assert left(1) == 0\n"


@pytest.fixture(autouse=True)
def no_real_lizard(monkeypatch):
    monkeypatch.setattr(touch, "run_lizard", planted(lambda files: {p: [] for p in files}))


@pytest.fixture
def check(monkeypatch):
    """lib/check.py, the way crissp check says what the rules refuse since the last green commit (say_loosened)."""
    monkeypatch.delitem(sys.modules, "commit_rules", raising=False)
    module = _check()
    monkeypatch.setattr(module.touch, "run_lizard", planted(lambda files: {p: [] for p in files}))
    return module


def apart_lines(lines: list[str]) -> list[str]:
    """The lines of rule 3 (tests apart from the code) among what was said."""
    return [line for line in lines if "changed together with the code" in line]


def test_a_test_changed_in_its_own_commit_then_its_code_in_the_next_is_apart(tmp_path, check):
    """covers: E11-F11-02/AC-16 (the test agent's commit, then the build agent's: per commit, the test is apart)"""
    root = tmp_path / "project"
    base = shop(root)
    files(root, {TEST: NEW_TEST})
    commit(root)  # the test agent's commit: only the test's expectations, red against the code
    files(root, {CODE: NEW_CODE})
    commit(root)  # the build agent's commit: only the code the test reaches
    said = check.say_loosened(root, base, io.StringIO())
    assert apart_lines(said) == [], said
    assert apart_lines(commit_rules.since(root, base).refused) == []


def test_a_test_changed_in_the_same_commit_as_its_code_is_refused(tmp_path, check):
    """covers: E11-F11-02/AC-16 (one commit with both: still refused, the same line as before)"""
    root = tmp_path / "project"
    base = shop(root)
    files(root, {TEST: NEW_TEST, CODE: NEW_CODE})
    commit(root)
    said = check.say_loosened(root, base, io.StringIO())
    assert apart_lines(said) == [TOGETHER], said
    assert apart_lines(commit_rules.since(root, base).refused) == [TOGETHER]


def test_a_commit_with_both_is_refused_wherever_it_sits_in_the_range(tmp_path, check):
    """covers: E11-F11-02/AC-16 (per commit since the last green one, not only the last commit)"""
    root = tmp_path / "project"
    base = shop(root)
    files(root, {TEST: NEW_TEST, CODE: NEW_CODE})
    commit(root)  # test and code together
    files(root, {"README.md": "# shop\n"})
    commit(root)  # then something else
    said = check.say_loosened(root, base, io.StringIO())
    assert apart_lines(said) == [TOGETHER], said
    assert apart_lines(commit_rules.since(root, base).refused) == [TOGETHER]


def test_the_hook_judges_what_is_staged_as_one_commit_unchanged(tmp_path):
    """covers: E11-F11-02/AC-16 (the hook's single-commit view: both staged is refused, the code staged after its
    test's own commit passes)"""
    root = tmp_path / "project"
    shop(root)
    files(root, {TEST: NEW_TEST, CODE: NEW_CODE})
    git(root, "add", "-A")
    assert apart_lines(commit_rules.staged(root).refused) == [TOGETHER]
    git(root, "reset", "-q", "--hard")
    files(root, {TEST: NEW_TEST})
    commit(root)
    files(root, {CODE: NEW_CODE})
    git(root, "add", "-A")
    assert apart_lines(commit_rules.staged(root).refused) == []


def test_a_commit_with_both_in_the_middle_of_the_range_is_refused(tmp_path, check):
    """covers: E11-F11-02/AC-16 (every commit of the range is walked, not only the first or the last)"""
    root = tmp_path / "project"
    base = shop(root)
    files(root, {"README.md": "# shop\n"})
    commit(root)  # something else first
    files(root, {TEST: NEW_TEST, CODE: NEW_CODE})
    commit(root)  # test and code together, in the middle
    files(root, {"README.md": "# the shop\n"})
    commit(root)  # something else after
    said = check.say_loosened(root, base, io.StringIO())
    assert apart_lines(said) == [TOGETHER], said


def test_a_change_has_a_test_is_judged_over_the_whole_range(tmp_path, check):
    """covers: E11-F11-02/AC-16 (only tests apart is judged per commit: code in one commit and the test that reaches it
    in the next is no "is new and no test reaches it" on the range)"""
    root = tmp_path / "project"
    base = shop(root)
    files(root, {"app/backend/shop/stock.py": STOCK})
    commit(root)  # the code, no test reaches it yet
    files(root, {"app/backend/tests/test_stock.py": TEST_STOCK})
    commit(root)  # its test
    said = check.say_loosened(root, base, io.StringIO())
    assert said == [], said


def _branch(root: Path, made: list[dict[str, str]]) -> str:
    """A side branch from HEAD with one commit per dict, merged back with a merge commit after a commit on the first
    parent's line; the base (HEAD before)."""
    base = git(root, "rev-parse", "HEAD").strip()
    line = git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
    git(root, "checkout", "-q", "-b", "side")
    for one in made:
        files(root, one)
        commit(root)
    git(root, "checkout", "-q", line)
    files(root, {"README.md": "# shop\n"})
    commit(root)
    git(root, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    return base


def test_a_side_branch_commit_with_both_is_refused_once_through_its_merge(tmp_path, check):
    """covers: E11-F11-02/AC-16 (the side branch's own commit is walked and refused; the merge commit is not judged,
    so the line is said once)"""
    root = tmp_path / "project"
    shop(root)
    base = _branch(root, [{TEST: NEW_TEST, CODE: NEW_CODE}])
    said = check.say_loosened(root, base, io.StringIO())
    assert apart_lines(said) == [TOGETHER], said


def test_a_branch_that_kept_its_test_apart_passes_when_merged(tmp_path, check):
    """covers: E11-F11-02/AC-16 (the product owner's decision: the branch's own commits are walked, each against its
    parent, and a merge commit itself is not judged; a --no-ff merge of a test commit then a code commit passes)"""
    root = tmp_path / "project"
    shop(root)
    base = _branch(root, [{TEST: NEW_TEST}, {CODE: NEW_CODE}])
    said = check.say_loosened(root, base, io.StringIO())
    assert apart_lines(said) == [], said


def _repository(root: Path) -> dict[str, bytes]:
    return {name: (root / ".git" / name).read_bytes() for name in ("index", "config", "HEAD")}


def test_under_the_hooks_git_environment_the_walk_judges_the_project_and_leaves_another_alone(tmp_path, monkeypatch):
    """covers: E11-F11-02/AC-16, E11-F11-02/AC-10 (the walk's git runs without GIT_DIR and GIT_INDEX_FILE)"""
    root, canary = tmp_path / "project", tmp_path / "canary"
    base = shop(root)
    files(root, {TEST: NEW_TEST, CODE: NEW_CODE})
    commit(root)
    changes = gatekeep.since(root, base)
    canary.mkdir()
    git(canary, "init", "-q")
    files(canary, {"a.txt": "a"})
    commit(canary)
    before = _repository(canary)
    monkeypatch.setenv("GIT_DIR", str(canary / ".git"))
    monkeypatch.setenv("GIT_INDEX_FILE", str(canary / ".git" / "index"))
    said = test_first_commits.structural(root, changes, base)
    assert apart_lines(said) == [TOGETHER], said
    assert _repository(canary) == before, "the walk changed the other repository's index, config or HEAD"
