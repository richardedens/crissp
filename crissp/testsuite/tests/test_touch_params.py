"""Fewer parameters is simpler (lib/touch.py, E11-F11-02 AC-14): a legacy function touched must leave simpler, and taking
its parameters into one typed object is simpler, as lower complexity, cognitive complexity and fewer lines are. A
refusal says each score as it is now, never the old ones. Lizard is stood in (lizard_kit.python_lizard)."""

import json
import sys
from pathlib import Path

import pytest
from lizard_kit import python_lizard

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import touch

FIVE = "def order(a, b, c, d, e):\n    return a + b + c + d + e\n"
ONE = "def order(o: Order):\n    return o.a + o.b + o.c + o.d + o.e\n"
SIX = "def order(a, b, c, d, e, f):\n    return a + b + c + d + e + f\n"
FOUR_LONGER = "def order(a, b, c, d):\n    total = a + b\n    return total + c + d\n"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"audit": {"quality": {"paths": ["app"]}}}))
    return tmp_path


def judged(repo: Path, old: str, new: str) -> list[str]:
    return touch.check(repo, [("app/shop.py", old.encode(), new.encode())], lizard=python_lizard)


def test_five_parameters_taken_into_one_typed_object_passes(repo):
    """covers: E11-F11-02/AC-14"""
    assert judged(repo, FIVE, ONE) == []


def test_a_refusal_says_the_scores_as_they_are_now(repo):
    """covers: E11-F11-02/AC-14 (six parameters to four, one line longer: refused for the lines, said with four)"""
    said = judged(repo, SIX, FOUR_LONGER)
    assert said and said[0].startswith("app/shop.py::order was changed"), said
    assert "still parameters 6" not in said[0], said[0]
    assert "parameters 4" in said[0] and "lines 3" in said[0], said[0]
