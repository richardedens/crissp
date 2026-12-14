"""Red first and a parametrize list that gains a value (E11-F11-02/AC-3, review R3): the value is a new case, judged at
HEAD and at the base by real pytest in the test folder's own venv; only the values there were before the change are
taken as old. The base's cases are what its own test file holds, never what the change lays into its worktree."""

import sys
from pathlib import Path

from first_kit import commit, files, shop, venv

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import test_first
import test_first_judge

MORE = "import pytest\n\n\n@pytest.mark.parametrize('a', [1])\ndef test_a(a):\n    assert a\n"


def test_a_value_a_parametrize_list_gains_is_judged_never_taken_as_there_before(tmp_path):
    """covers: E11-F11-02/AC-3 (the new value passes at both sides: was never red; the old value is no new case)"""
    root = tmp_path / "project"
    shop(root)
    venv(root / "app/backend", tmp_path / "python.log")
    files(root, {"app/backend/tests/test_more.py": MORE})
    base = commit(root)
    files(root, {"app/backend/tests/test_more.py": MORE.replace("[1]", "[1, 2]")})
    commit(root)
    said = test_first.red_first(root, base)
    where = "app/backend/tests/test_more.py::test_a[2]"
    assert said == [test_first_judge.Lines(base).said(where, test_first_judge.NEVER_RED)], said
