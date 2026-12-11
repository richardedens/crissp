"""crissp/testsuite/lib/ruff_hold.py (E11-F1-02, D-06): ruff's new complexity rules found the knots a part already had,
and those must not block a one-line fix. The hold counts ruff's findings per function and rule
(crissp/testsuite/lint-baseline.json, the folder's "functions"): a function it names keeps up to its count, a new
function or one more finding is red, and a full green run shrinks it. Without a baseline every finding is red."""

import io
import json
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import baseline_limits
import limits
import lint_ratchet
import ruff_hold

NOW = baseline_limits.hard_of(limits.CRISSP)  # the limits a baseline written now records (E12-F1-06)

SOURCE = '''"""A module."""

X = 1  # a module-level line


class Shop:
    def open(self):
        def inner():
            return 1

        return inner


@decorated
def tidy():
    return 2
'''


def test_a_line_is_in_the_innermost_function_or_class_it_is_in():
    spans = ruff_hold.spans(SOURCE)
    assert ruff_hold.where(spans, 3) == "<module>"
    assert ruff_hold.where(spans, 6) == "Shop"
    assert ruff_hold.where(spans, 7) == "Shop.open"
    assert ruff_hold.where(spans, 9) == "Shop.open.inner"
    assert ruff_hold.where(spans, 11) == "Shop.open"
    assert ruff_hold.where(spans, 14) == "tidy"  # its decorator belongs to it
    assert ruff_hold.spans("def broken(:\n") == []  # ruff says what is wrong with it


def report(folder: Path, *hits: tuple[str, str, int]) -> list[dict]:
    """ruff's JSON report: (file, rule, line) each."""
    return [
        {
            "filename": str(folder / file),
            "code": rule,
            "location": {"row": line, "column": 1},
            "message": f"{rule} says",
        }
        for file, rule, line in hits
    ]


def shop(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "shop.py").write_text(SOURCE)
    return folder


def test_the_findings_say_their_file_function_and_rule(tmp_path):
    folder = shop(tmp_path / "app")
    found = ruff_hold.findings(report(folder, ("shop.py", "C901", 7), ("shop.py", None, 1)), folder)
    assert found[0] == {
        "file": "shop.py",
        "rule": "C901",
        "where": "Shop.open",
        "line": 7,
        "col": 1,
        "message": "C901 says",
    }
    assert found[1]["rule"] == "syntax"
    outside = ruff_hold.findings(report(tmp_path / "other", ("x.py", "F401", 1)), folder)
    assert outside[0]["file"] == (tmp_path / "other/x.py").as_posix() and outside[0]["where"] == "<module>"


def held(folder: Path, *hits) -> dict:
    return ruff_hold.baseline_of(ruff_hold.findings(report(folder, *hits), folder))


def test_without_a_baseline_every_finding_blocks(tmp_path):
    folder = shop(tmp_path)
    found = ruff_hold.findings(report(folder, ("shop.py", "C901", 7)), folder)
    blocking, allowed, tighter = ruff_hold.judge(found, None, complete=True)
    assert [b["why"] for b in blocking] == ["new: the baseline holds no C901 in Shop.open"]
    assert allowed == 0 and tighter is None


def test_a_held_function_keeps_its_count_and_one_more_or_a_new_function_blocks(tmp_path):
    folder = shop(tmp_path)
    known = held(folder, ("shop.py", "PLR2004", 7), ("shop.py", "PLR2004", 11))
    assert known == {"functions": {"shop.py::Shop.open": {"PLR2004": 2}}}
    again = ruff_hold.findings(report(folder, ("shop.py", "PLR2004", 7), ("shop.py", "PLR2004", 11)), folder)
    assert ruff_hold.judge(again, known, complete=True) == ([], 2, None)
    more = ruff_hold.findings(report(folder, *[("shop.py", "PLR2004", n) for n in (7, 7, 11)]), folder)
    blocking, _, _ = ruff_hold.judge(more, known, complete=True)
    assert len(blocking) == 3 and blocking[0]["why"] == "3 of PLR2004 in Shop.open, the baseline holds 2"
    elsewhere = ruff_hold.findings(report(folder, ("shop.py", "PLR2004", 15)), folder)  # tidy: a function it never held
    assert ruff_hold.judge(elsewhere, known, complete=True)[0][0]["why"] == "new: the baseline holds no PLR2004 in tidy"


def test_a_full_green_run_with_fewer_shrinks_the_baseline_and_a_partial_one_leaves_it(tmp_path):
    folder = shop(tmp_path)
    known = held(folder, ("shop.py", "PLR2004", 7), ("shop.py", "PLR2004", 11), ("shop.py", "C901", 15))
    fewer = ruff_hold.findings(report(folder, ("shop.py", "PLR2004", 7)), folder)
    assert ruff_hold.judge(fewer, known, complete=False) == ([], 1, None)  # the hook's staged files only
    assert ruff_hold.judge(fewer, known, complete=True) == (
        [],
        1,
        {"functions": {"shop.py::Shop.open": {"PLR2004": 1}}},
    )


def run(argv: list[str], stdin: str, monkeypatch, root: Path) -> int:
    monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
    return ruff_hold.main(argv, {"CRISSP_ROOT": str(root)})


def test_start_writes_the_folders_baseline_once_and_judge_holds_it(tmp_path, monkeypatch, capsys):
    folder = shop(tmp_path / "app/backend")
    found = json.dumps(report(folder, ("shop.py", "C901", 7)))
    assert run(["start", str(folder)], found, monkeypatch, tmp_path) == 0
    assert "ruff: the lint baseline of app/backend holds 1 finding(s)" in capsys.readouterr().out
    folders = lint_ratchet.load(tmp_path)
    assert folders["app/backend"] == {"functions": {"shop.py::Shop.open": {"C901": 1}}, "limits": {"functions": NOW}}
    assert run(["start", str(folder)], found, monkeypatch, tmp_path) == 1  # it only shrinks
    assert "has its baseline already" in capsys.readouterr().out
    assert run(["judge", str(folder), "--complete"], found, monkeypatch, tmp_path) == 0
    assert "ruff: clean; 1 finding(s) held by crissp/testsuite/lint-baseline.json" in capsys.readouterr().out
    assert run(["judge", str(folder), "--complete"], "[]", monkeypatch, tmp_path) == 0
    assert "the baseline shrank" in capsys.readouterr().out and lint_ratchet.load(tmp_path)["app/backend"] == {
        "functions": {},
        "limits": {"functions": NOW},
    }
    assert run(["judge", str(folder)], found, monkeypatch, tmp_path) == 1
    said = capsys.readouterr().out.splitlines()
    assert said == [
        "shop.py:7:1: C901 C901 says (new: the baseline holds no C901 in Shop.open)",
        "ruff: 1 finding(s)",
    ]


def test_the_functions_part_is_written_and_shrunk_next_to_the_files_part(tmp_path, monkeypatch, capsys):
    """crissp's own folder "." holds the JavaScript ratchet's "files" too: ruff never writes over them."""
    folder = shop(tmp_path / "app/backend")
    files = {"web/a.js": {"sha256": "0", "rules": {"complexity": 1}}}
    lint_ratchet.put(tmp_path, "app/backend", "files", files)
    found = json.dumps(report(folder, ("shop.py", "C901", 7)))
    assert run(["start", str(folder)], found, monkeypatch, tmp_path) == 0  # the files part is no functions baseline
    assert run(["judge", str(folder), "--complete"], "[]", monkeypatch, tmp_path) == 0
    assert lint_ratchet.load(tmp_path)["app/backend"] == {"files": files, "functions": {}, "limits": {"functions": NOW}}


def test_a_ruff_that_wrote_no_report_is_red_and_wrong_arguments_say_how(tmp_path, monkeypatch, capsys):
    assert run(["judge", str(tmp_path)], "", monkeypatch, tmp_path) == 1
    assert "ruff wrote no report" in capsys.readouterr().out
    assert run(["judge", str(tmp_path)], '{"not": "a list"}', monkeypatch, tmp_path) == 1
    assert run(["start", str(tmp_path)], "", monkeypatch, tmp_path) == 1
    assert run(["judge"], "[]", monkeypatch, tmp_path) == 2
    assert run(["other", str(tmp_path)], "[]", monkeypatch, tmp_path) == 2
    assert "usage" in capsys.readouterr().err


def test_the_planted_knot_proves_ruff_s_complexity_rule_and_never_counts(tmp_path, capsys):
    """E11-F3-02 for ruff: every run lints a planted knot (complexity 20) beside the code; caught, it is taken out of
    the report; missed, the rule is off or looser than crissp's limits and the lint is red."""
    folder = shop(tmp_path)
    planted = tmp_path / "planted" / ruff_hold.CANARY
    hit = {"filename": str(planted), "code": "C901", "location": {"row": 1, "column": 1}, "message": "too complex"}
    found = [*report(folder, ("shop.py", "C901", 7)), hit]
    assert ruff_hold.caught(found, planted) == (found[:1], [])
    rest, problems = ruff_hold.caught(found[:1], planted)
    assert rest == found[:1] and "did not catch the planted knot" in problems[0]
    assert ruff_hold.caught(found, None) == (found, [])  # no knot planted: nothing to prove


def test_a_missed_knot_turns_the_judgement_red(tmp_path, monkeypatch, capsys):
    folder = shop(tmp_path / "app/backend")
    planted = tmp_path / "planted.py"
    assert run(["judge", str(folder), "--complete", "--canary", str(planted)], "[]", monkeypatch, tmp_path) == 1
    assert "ruff did not catch the planted knot" in capsys.readouterr().out
    hit = [{"filename": str(planted), "code": "C901", "location": {"row": 1, "column": 1}, "message": "m"}]
    assert run(["start", str(folder), "--canary", str(planted)], json.dumps(hit), monkeypatch, tmp_path) == 0


def test_the_planted_knot_is_written_for_the_shell(capsys):
    assert ruff_hold.main(["knot"], {}) == 0
    assert capsys.readouterr().out == ruff_hold.canary.KNOTS["crissp-canary/knot.py"]


# E12-F1-06: a product upgrades to stricter limits without going red on old code


def upgraded(tmp_path: Path) -> Path:
    """A folder whose baseline was written at the limits before E12-F1-04 (no record): route() was within them."""
    folder = shop(tmp_path / "app/backend")
    lint_ratchet.put(tmp_path, "app/backend", "functions", {"shop.py::Shop.open": {"PLR2004": 1}})
    return folder


OVER = (("shop.py", "PLR2004", 7), ("shop.py", "C901", 7), ("shop.py", "PLR0913", 7), ("shop.py", "PLR0917", 7))


def test_the_first_complete_run_at_stricter_limits_takes_in_the_limit_rules_findings_once(
    tmp_path, monkeypatch, capsys
):
    folder = upgraded(tmp_path)
    assert run(["judge", str(folder), "--complete"], json.dumps(report(folder, *OVER)), monkeypatch, tmp_path) == 0
    assert "took in the findings over crissp's stricter limits, once" in capsys.readouterr().out
    entry = lint_ratchet.load(tmp_path)["app/backend"]
    assert entry["functions"] == {"shop.py::Shop.open": {"C901": 1, "PLR0913": 1, "PLR0917": 1, "PLR2004": 1}}
    assert entry["limits"] == {"functions": NOW}
    grown = json.dumps(report(folder, *OVER, ("shop.py", "C901", 15)))  # now a new knot in tidy() is red
    assert run(["judge", str(folder), "--complete"], grown, monkeypatch, tmp_path) == 1
    assert "new: the baseline holds no C901 in tidy" in capsys.readouterr().out


def test_a_take_in_never_takes_another_rule_and_writes_nothing_then(tmp_path, monkeypatch, capsys):
    folder = upgraded(tmp_path)
    other = json.dumps(report(folder, *OVER, ("shop.py", "PLR2004", 11)))
    assert run(["judge", str(folder), "--complete"], other, monkeypatch, tmp_path) == 1
    assert "2 of PLR2004 in Shop.open, the baseline holds 1" in capsys.readouterr().out
    assert lint_ratchet.load(tmp_path)["app/backend"] == {"functions": {"shop.py::Shop.open": {"PLR2004": 1}}}


def test_the_hook_holds_the_limit_rules_findings_until_the_take_in_and_writes_nothing(tmp_path, monkeypatch, capsys):
    folder = upgraded(tmp_path)
    assert run(["judge", str(folder)], json.dumps(report(folder, *OVER)), monkeypatch, tmp_path) == 0
    assert "crissp repair --yes takes them in" in capsys.readouterr().out
    assert lint_ratchet.load(tmp_path)["app/backend"] == {"functions": {"shop.py::Shop.open": {"PLR2004": 1}}}


def test_start_takes_in_once_at_stricter_limits_and_refuses_after(tmp_path, monkeypatch, capsys):
    folder = upgraded(tmp_path)
    found = json.dumps(report(folder, *OVER))
    assert run(["start", str(folder)], found, monkeypatch, tmp_path) == 0
    assert "took in the findings over crissp's stricter limits, once" in capsys.readouterr().out
    assert lint_ratchet.load(tmp_path)["app/backend"]["limits"] == {"functions": NOW}
    assert run(["start", str(folder)], found, monkeypatch, tmp_path) == 1  # taken in: from now on it only shrinks
    assert "has its baseline already" in capsys.readouterr().out
    other = json.dumps(report(folder, *OVER, ("shop.py", "E501", 15)))
    lint_ratchet.put(tmp_path, "app/backend", "limits", None)
    assert run(["start", str(folder)], other, monkeypatch, tmp_path) == 1  # E501 is no limit rule: fix it first
    assert "nothing taken in" in capsys.readouterr().out


def test_a_baseline_at_the_limits_takes_nothing_in(tmp_path):
    folder = shop(tmp_path)
    known = {"functions": {}, "limits": {"functions": NOW}}
    found = ruff_hold.findings(report(folder, ("shop.py", "C901", 7)), folder)
    assert ruff_hold.taking(known, NOW) is False and ruff_hold.taking({"functions": {}}, NOW) is True
    assert ruff_hold.taking(None, NOW) is False  # no baseline: it is written whole
    assert len(ruff_hold.judge(found, known, complete=True)[0]) == 1
