"""crissp/testsuite/lib/baseline_limits.py (E12-F1-06): every baseline records the limits it was taken at, so a newer
crissp with stricter limits knows what to take in once, and a baseline whose recorded limits went up is a loosened
gate. A baseline without a record was taken at the limits before E12-F1-04."""

import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import baseline_limits
import limits


def test_the_limits_held_are_recorded_by_their_hard_value():
    held = limits.parse(None)["limits"]
    recorded = baseline_limits.hard_of(held)
    assert recorded["ccn"] == 10 and recorded["params"] == 4 and recorded["file_lines"] == 400
    assert set(recorded) == set(limits.CRISSP)


def test_a_baseline_without_a_record_was_taken_at_the_limits_before_e12_f1_04():
    assert baseline_limits.recorded(None) == baseline_limits.LEGACY
    assert baseline_limits.recorded({"ccn": "15"}) == baseline_limits.LEGACY  # not a record: whole numbers only
    assert baseline_limits.LEGACY["ccn"] == 15 and baseline_limits.LEGACY["file_lines"] == 500
    assert baseline_limits.recorded({"ccn": 10}) == {"ccn": 10}


def test_tightened_names_the_limits_that_are_stricter_now_or_new():
    was = {"ccn": 15, "params": 6, "nloc": 50}
    assert baseline_limits.tightened({"ccn": 10, "params": 6, "nloc": 50}, was) == ["ccn"]
    assert baseline_limits.tightened({"ccn": 15, "params": 6, "nloc": 50, "props": 8}, was) == ["props"]
    assert baseline_limits.tightened({"ccn": 15, "params": 6, "nloc": 60}, was) == []  # looser is never tightened


def test_raised_names_the_recorded_limits_that_went_up_or_were_dropped():
    was = {"ccn": 10, "params": 4}
    assert baseline_limits.raised(was, {"ccn": 10, "params": 4}) == []
    assert baseline_limits.raised(was, {"ccn": 20, "params": 4}) == ["ccn"]
    assert baseline_limits.raised(was, {"ccn": 10}) == ["params"]
    assert baseline_limits.raised(was, {"ccn": 9, "params": 4, "props": 8}) == []


def test_the_limit_rules_are_those_whose_threshold_is_a_limit():
    for rule in ("C901", "PLR0913", "PLR0917", "PLR1702", "complexity", "max-lines", "selector-max-specificity"):
        assert baseline_limits.limit_rule(rule), rule
    for rule in ("F401", "E501", "no-nested-ternary", "react/no-multi-comp", "S101"):
        assert not baseline_limits.limit_rule(rule), rule
