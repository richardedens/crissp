"""A test written first holds the code that comes after it (lib/test_first.py Seen.kept, E11-F11-02): the test agent
commits a test of a module that is not there yet; the build commit that adds the module changes no test, and that test,
there before and left alone, reaches the new code. A test the change leaves alone holds only what it reaches."""

import sys
from pathlib import Path

from first_kit import commit, files, shop
from gitrepo import git

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import gatekeep
import test_first

TEST_STOCK = "from shop.stock import left\n\n\ndef test_left():\n    assert left(1) == 0\n"
STOCK = "def left(a):\n    return a - 1\n\n\ndef right(a):\n    return a + 1\n"


def test_a_test_committed_before_its_module_holds_the_module_its_build_adds(tmp_path):
    """covers: E11-F11-02/AC-6 (changed code that a test there before reaches is not refused)"""
    root = tmp_path / "project"
    shop(root)
    files(root, {"app/backend/tests/test_stock.py": TEST_STOCK})
    commit(root)  # the test agent's commit: red, no shop.stock yet
    files(root, {"app/backend/shop/stock.py": "def left(a):\n    return a - 1\n"})
    git(root, "add", "-A")
    assert test_first.structural(root, gatekeep.staged(root)) == []


def test_a_test_left_alone_holds_only_what_it_reaches(tmp_path):
    """covers: E11-F11-02/AC-6 (a kept test excuses nothing it does not reach)"""
    root = tmp_path / "project"
    shop(root)
    files(root, {"app/backend/tests/test_stock.py": TEST_STOCK})
    commit(root)
    files(root, {"app/backend/shop/stock.py": STOCK, "app/backend/shop/money.py": "def cents(a):\n    return a\n"})
    git(root, "add", "-A")
    said = test_first.structural(root, gatekeep.staged(root))
    assert [line.split(": ")[1] for line in said] == ["app/backend/shop/money.py::cents"]
