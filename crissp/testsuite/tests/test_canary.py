"""crissp/testsuite/lib/canary.py (E11-F3-02): every check that judges complexity first proves it still works on a case
planted at run time. A check that does not catch its canary is red: it looks exactly like clean code otherwise."""

import importlib.util
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
spec = importlib.util.spec_from_file_location("canary_under_test", LIB / "canary.py")
canary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(canary)


def caught(files):
    return {p: [{"name": "knot", "line": 1, "end": 40, "ccn": 20, "nloc": 40, "params": 1}] for p in files}


def test_the_planted_knots_are_over_every_limit_they_test():
    assert set(canary.KNOTS) == {"crissp-canary/knot.py", "crissp-canary/knot.ts"}
    assert canary.missed(caught(canary.KNOTS)) == []


def test_a_measure_that_misses_a_planted_knot_says_the_check_does_not_work():
    blind = {**caught(canary.KNOTS), "crissp-canary/knot.ts": []}
    assert canary.missed(blind) == [
        "canary not caught: a planted TypeScript function of cyclomatic complexity 20 was not measured as such, so "
        "the complexity check does not work"
    ]
    weak = {p: [{**f, "ccn": 3} for f in fs] for p, fs in caught(canary.KNOTS).items()}
    assert len(canary.missed(weak)) == 2


def test_the_cognitive_measure_and_the_suppression_hunt_prove_themselves(monkeypatch):
    assert canary.unproven() == []
    monkeypatch.setattr(canary.cognitive, "functions", lambda text: [{"function": "knot", "cognitive": 1}])
    monkeypatch.setattr(canary.gatekeep, "added_suppressions", lambda old, new: [])
    said = canary.unproven()
    assert said[0] == (
        "canary not caught: a planted Python function of cognitive complexity 19 was measured at 1, so the "
        "cognitive complexity check does not work"
    )
    assert said[1] == "canary not caught: the suppression hunt did not find # noqa: C901"
    assert len(said) == 1 + len(canary.MARKERS)
