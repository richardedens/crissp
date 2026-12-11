"""crissp/testsuite/lib/baseline_moves.py (E12-F1-06): how a baseline may move without the product owner. It only
gets stricter, except once: when its recorded limits came down to crissp's stricter ones, it takes in what is over
them as it is (the quality ratchet: what was within the old limit; a lint folder: the limit rules' findings), and the
clean parts may narrow. A recorded limit that went up or was dropped is a loosened gate."""

import json
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import baseline_limits
import baseline_moves
import gatekeep

OLD = dict(baseline_limits.LEGACY)  # the limits before E12-F1-04: ccn 15, cognitive 15, file_lines 500, params 6
NEW = {**OLD, "ccn": 10, "cognitive": 10, "file_lines": 400, "params": 4, "nloc": 50, "nesting": 3}
QUALITY = "crissp/testsuite/quality-baseline.json"
LINT = "crissp/testsuite/lint-baseline.json"
CLEAN = "crissp/testsuite/clean-paths.json"


def test_numbers_are_every_number_by_its_path():
    assert baseline_moves.numbers(["a", 1, [2.5]]) == {"/1": 1.0, "/2/0": 2.5}


def quality(complex_=None, limits=None, **more):
    return {"complex": complex_ or {}, "duplicated_lines": 0, **({"limits": limits} if limits else {}), **more}


def test_the_quality_baseline_takes_in_what_was_within_the_old_limit_when_its_limits_came_down():
    before = quality({"a.py::old": 20})  # taken at the earlier limits, no record
    after = quality({"a.py::old": 20, "a.py::route": 12}, NEW, long_files={"a.py": 450}, cognitive={"a.py::route": 11})
    assert baseline_moves.quality(before, after)


def test_a_quality_take_in_never_holds_what_was_over_the_old_limit_or_grew():
    before = quality({"a.py::old": 20})
    assert not baseline_moves.quality(before, quality({"a.py::old": 20, "a.py::new": 16}, NEW))  # over 15 already
    assert not baseline_moves.quality(before, quality({"a.py::old": 21}, NEW))  # grew
    assert not baseline_moves.quality(before, quality({"a.py::old": 20}, NEW, duplicated_lines=3))


def test_without_lower_limits_the_quality_baseline_only_goes_down():
    at_new = quality({"a.py::old": 20}, NEW)
    assert baseline_moves.quality(at_new, quality({"a.py::old": 18}, NEW))
    assert not baseline_moves.quality(at_new, quality({"a.py::old": 20, "a.py::route": 12}, NEW))
    assert not baseline_moves.quality(quality(), quality({"a.py::route": 12}))  # no record on either side


def test_a_hand_raised_or_dropped_recorded_limit_is_a_loosened_quality_baseline():
    at_new = quality({}, NEW)
    assert not baseline_moves.quality(at_new, quality({}, {**NEW, "ccn": 20}))
    assert not baseline_moves.quality(at_new, quality({}))  # dropped: read as the earlier, looser limits
    assert not baseline_moves.quality(at_new, quality({"a.py::route": 12}, {**NEW, "ccn": 15}))


def folder(functions=None, files=None, limits=None):
    entry = {}
    if functions is not None:
        entry["functions"] = functions
    if files is not None:
        entry["files"] = files
    return entry | ({"limits": limits} if limits else {})


def test_a_lint_folder_takes_in_its_limit_rules_findings_when_its_limits_came_down():
    before = {"folders": {"app/backend": folder({"a.py::old": {"E501": 1}})}}
    after = {
        "folders": {
            "app/backend": folder(
                {"a.py::old": {"E501": 1, "C901": 1}, "a.py::route": {"C901": 1, "PLR0913": 1, "PLR0917": 1}},
                limits={"functions": NEW},
            )
        }
    }
    assert baseline_moves.lint(before, after)
    files_before = {"folders": {"app/frontend": folder(files={"a.ts": {"sha256": "x", "rules": {"complexity": 1}}})}}
    files_after = {
        "folders": {
            "app/frontend": folder(
                files={"a.ts": {"sha256": "x", "rules": {"complexity": 2, "max-lines": 1}}}, limits={"files": NEW}
            )
        }
    }
    assert baseline_moves.lint(files_before, files_after)


def test_a_lint_take_in_holds_no_other_rule_and_no_other_part():
    before = {"folders": {".": folder({"a.py::old": {"E501": 1}}, {})}}
    other_rule = {"folders": {".": folder({"a.py::old": {"E501": 2}}, {}, {"functions": NEW})}}
    assert not baseline_moves.lint(before, other_rule)
    other_part = {  # the functions part took in; the files part's limits were not recorded lower
        "folders": {".": folder({"a.py::old": {"E501": 1}}, {"a.js": {"rules": {"complexity": 1}}}, {"functions": NEW})}
    }
    assert not baseline_moves.lint(before, other_part)


def test_a_hand_raised_lint_limit_is_a_loosened_gate_and_lower_is_stricter():
    held = {"folders": {"app/backend": folder({}, limits={"functions": NEW})}}
    raised = {"folders": {"app/backend": folder({"a.py::f": {"C901": 1}}, limits={"functions": {**NEW, "ccn": 20}})}}
    assert not baseline_moves.lint(held, raised)
    dropped = {"folders": {"app/backend": folder({})}}
    assert not baseline_moves.lint(held, dropped)
    stricter = {"folders": {"app/backend": folder({}, limits={"functions": {**NEW, "ccn": 8}})}}
    assert baseline_moves.lint(held, stricter)
    assert baseline_moves.lint(held, {"folders": {}})  # a folder that left: nothing held any more


def test_the_clean_parts_narrow_only_with_their_limits_coming_down():
    before = {"clean": ["app"]}
    narrowed = {"clean": ["app/frontend"], "limits": NEW}
    assert baseline_moves.clean(before, narrowed)
    assert not baseline_moves.clean({"clean": ["app"], "limits": NEW}, narrowed)  # no lower limits: only grows
    assert not baseline_moves.clean({"clean": ["app"], "limits": NEW}, {"clean": ["app"], "limits": OLD})
    assert baseline_moves.clean(before, {"clean": ["app", "lib"]})
    assert not baseline_moves.clean(before, {"clean": "app", "limits": NEW})


def test_the_gate_judges_each_baseline_by_its_moves(tmp_path):
    def change(rel, old, new):
        return gatekeep.check(tmp_path, [(rel, json.dumps(old).encode(), json.dumps(new).encode())])

    assert change(QUALITY, quality(), quality({"a.py::route": 12}, NEW)) == []
    assert change(QUALITY, quality({}, NEW), quality({}, {**NEW, "ccn": 20}))[0].startswith(QUALITY)
    lint_old = {"folders": {"app/backend": folder({})}}
    assert (
        change(LINT, lint_old, {"folders": {"app/backend": folder({"a::f": {"C901": 1}}, limits={"functions": NEW})}})
        == []
    )
    assert change(CLEAN, {"clean": ["app"]}, {"clean": [], "limits": NEW}) == []
    assert change(CLEAN, {"clean": ["app"], "limits": NEW}, {"clean": [], "limits": NEW})[0].startswith(CLEAN)
