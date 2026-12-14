"""crissp/testsuite/lib/quality.py: Sonar-style metrics (complexity, duplication) held by a ratchet: they may only get
better, like coverage. Lizard is stood in: never a real run in a test."""

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
spec = importlib.util.spec_from_file_location("quality_under_test", LIB / "quality.py")
quality = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quality)

BLOCK = "".join(f"    total = total + values[{n}] * {n + 1}\n" for n in range(12))


def row(file, function, ccn, start=1):
    """One line of lizard --csv: nloc, ccn, token, param, length, location, file, function, long_name, start, end."""
    return f'5,{ccn},40,1,6,"{function}@{start}-{start + 5}@{file}","{file}","{function}","{function}( x )",{start},{start + 5}'


class Lizard:
    """Stands in for the pinned lizard: answers with the CSV rows it was given, and records what it was asked."""

    def __init__(self, rows=(), code=0, err="", blind=False):
        self.rows, self.code, self.err, self.calls = list(rows), code, err, []
        self.sees_canaries = (
            not blind and code == 0
        )  # the planted knots, as lizard measures them; a failed run says nothing

    def __call__(self, argv, cwd):
        self.calls.append((argv, cwd))
        planted = [row(a, "knot", 20) for a in argv if a.startswith("crissp-canary/") and self.sees_canaries]
        return self.code, "\n".join([*self.rows, *planted]) + "\n", self.err


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "app/backend").mkdir(parents=True)
    (tmp_path / "app/frontend/src").mkdir(parents=True)
    (tmp_path / "app/backend/shop.py").write_text("def price(values):\n    total = 0\n" + BLOCK + "    return total\n")
    (tmp_path / "app/backend/tests").mkdir()
    (tmp_path / "app/backend/tests/test_shop.py").write_text("def test_price():\n    assert True\n")
    (tmp_path / "app/frontend/src/cart.js").write_text("export const cart = [];\n")
    (tmp_path / "app/frontend/README.md").write_text("not code\n")
    return tmp_path


CONF = {"paths": ["app"]}


def test_files_are_the_code_under_the_paths_without_tests_or_vendored_code(repo):
    (repo / "app/frontend/node_modules/x").mkdir(parents=True)
    (repo / "app/frontend/node_modules/x/index.js").write_text("x\n")
    assert quality.files(repo, CONF) == ["app/backend/shop.py", "app/frontend/src/cart.js"]
    assert quality.files(repo, {"paths": ["app"], "exclude": ["*/frontend/*"]}) == ["app/backend/shop.py"]


def test_files_are_the_tracked_ones_in_a_git_repository(repo):
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "app/backend/shop.py"], cwd=repo, check=True)
    assert quality.files(repo, CONF) == ["app/backend/shop.py"]


def test_a_path_that_is_not_there_yet_is_listed_never_a_failure(repo):
    assert quality.absent(repo, {"paths": ["app", "web"]}) == ["web"]


AT_1 = {"line": 1, "end": 6, "nloc": 5, "params": 1}


def test_complexity_comes_from_the_pinned_lizard_per_function(repo):
    lizard = Lizard(
        [
            row("app/backend/shop.py", "price", 18, 1),
            row("app/backend/shop.py", "price", 4, 30),
            row("app/frontend/src/cart.js", "add", 3),
        ]
    )
    measured = quality.complexity(repo, ["app/backend/shop.py", "app/frontend/src/cart.js"], lizard)
    assert measured == {
        "app/backend/shop.py::price": {"file": "app/backend/shop.py", "function": "price", **AT_1, "ccn": 18},
        "app/frontend/src/cart.js::add": {"file": "app/frontend/src/cart.js", "function": "add", **AT_1, "ccn": 3},
    }  # two functions of one name: the worst counts; its length and parameters too (E11-F5-01)
    ((argv, cwd),) = lizard.calls
    assert argv[:6] == ["uv", "tool", "run", "--quiet", "--from", quality.LIZARD] and "--csv" in argv and cwd == repo
    assert argv[-2:] == ["app/backend/shop.py", "app/frontend/src/cart.js"]


def test_a_lizard_that_cannot_run_is_a_problem_never_a_pass(repo):
    with pytest.raises(quality.QualityError, match=r"lizard could not run.*no uv"):
        quality.complexity(repo, ["app/backend/shop.py"], Lizard(code=2, err="no uv"))
    assert quality.complexity(repo, [], Lizard(code=2)) == {}  # nothing to measure: lizard is not asked


def test_duplication_finds_the_same_lines_in_two_files_whatever_their_indent(repo):
    (repo / "app/backend/copy.py").write_text(
        "def other(values):\n  total = 1\n" + BLOCK.replace("    ", "  ") + "  return 0\n"
    )
    found = quality.duplication(repo, ["app/backend/copy.py", "app/backend/shop.py"], 10)
    assert found["lines"] == 24 and found["of"] == 30 and found["percent"] == 80.0
    (block,) = found["blocks"]
    assert block == {"lines": 12, "at": [["app/backend/copy.py", 3], ["app/backend/shop.py", 3]]}


def test_duplication_skips_blank_lines_braces_and_comments_and_blocks_below_the_minimum(repo):
    trivial = "".join("}\n\n# a comment\n)\n" for _ in range(20))
    (repo / "a.js").write_text(trivial)
    (repo / "b.js").write_text(trivial)
    assert quality.duplication(repo, ["a.js", "b.js"], 10)["lines"] == 0
    assert quality.duplication(repo, ["app/backend/shop.py"], 10)["lines"] == 0  # one file, no copy
    assert quality.duplication(repo, [], 10) == {"min_lines": 10, "lines": 0, "of": 0, "percent": 0.0, "blocks": []}


def test_a_copy_inside_one_file_counts_too(repo):
    (repo / "twice.py").write_text("def a(values):\n" + BLOCK + "\n\ndef b(values):\n" + BLOCK)
    found = quality.duplication(repo, ["twice.py"], 10)
    assert found["lines"] == 24 and found["blocks"][0]["at"] == [["twice.py", 2], ["twice.py", 17]]


def measured(over=None, dup=0):
    over = over or {}
    return {
        "complex": {
            k: {"file": k.split("::")[0], "function": k.split("::")[1], "line": 1, "ccn": v} for k, v in over.items()
        },
        "duplication": {"lines": dup, "of": 100, "percent": float(dup)},
    }


def test_the_first_run_sets_the_baseline():
    verdict, baseline = quality.judge(measured({"a.py::f": 20}, 12), None)
    assert verdict == [] and baseline == {"complex": {"a.py::f": 20}, "duplicated_lines": 12}


def test_a_new_complex_function_more_complexity_or_more_copies_fail():
    base = {"complex": {"a.py::f": 20}, "duplicated_lines": 12}
    verdict, kept = quality.judge(measured({"a.py::f": 22, "b.py::g": 16}, 13), base)
    assert verdict == [
        "a.py::f grew more complex: cyclomatic complexity 22, was 20",
        "b.py::g is new and too complex: cyclomatic complexity 16 (at most 10)",
        "more duplicated lines: 13, was 12",
    ]
    assert kept == base  # a red run never moves the baseline


def test_a_green_run_ratchets_the_baseline_down():
    base = {"complex": {"a.py::f": 20, "b.py::g": 17}, "duplicated_lines": 12}
    verdict, kept = quality.judge(measured({"a.py::f": 18}, 5), base)
    assert verdict == [] and kept == {"complex": {"a.py::f": 18}, "duplicated_lines": 5}


def test_accept_takes_the_numbers_as_they_are_with_the_reason():
    kept = quality.accepted(measured({"a.py::f": 30}, 40), "a parser that is complex by nature", "2026-11-28")
    assert kept == {
        "complex": {"a.py::f": 30},
        "duplicated_lines": 40,
        "accepted": {"reason": "a parser that is complex by nature", "on": "2026-11-28"},
    }


def suites(repo, conf):
    (repo / "crissp/testsuite").mkdir(parents=True, exist_ok=True)
    (repo / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": [], "audit": {"quality": conf}}))


def test_main_measures_writes_the_results_and_ratchets(repo, monkeypatch, capsys):
    suites(repo, {"paths": ["app", "web"], "complexity": 10, "duplicate_lines": 10})
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 18)]))
    assert quality.main(["quality.py"], repo) == 0  # the first run: the baseline is set
    said = capsys.readouterr().out
    assert "app/backend/shop.py::price  cyclomatic complexity 18" in said and "baseline set" in said
    assert "not there yet, not measured: web" in said
    report = json.loads((repo / "crissp/testsuite/results/quality.json").read_text())
    assert report["ok"] and report["functions_over"] == 1 and report["regressions"] == []
    # E11-F5-01: what the Complexity page shows, with the same scores, and the run in its trend
    assert [(c["function"], c["ccn"], c["over"]) for c in report["candidates"]] == [("price", 18, ["ccn"])]
    assert report["distribution"][2] == {"band": "16–29", "functions": 1}
    assert {"file": "app/backend/shop.py", "lines": 15, "worst": 18} in report["sizes"]
    history = repo / "crissp/testsuite/results/quality-history.jsonl"
    assert json.loads(history.read_text())["candidates"] == 1
    base = repo / "crissp/testsuite/quality-baseline.json"
    assert json.loads(base.read_text()) == {
        "complex": {"app/backend/shop.py::price": 18},
        "cognitive": {},
        "long_files": {},
        "duplicated_lines": 0,
        "limits": RECORD,  # E12-F1-06: the limits it was taken at; E11-F1-07: test files held too
    }

    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 19)]))
    assert quality.main(["quality.py"], repo) == 1
    said = capsys.readouterr().out
    assert "REGRESSION app/backend/shop.py::price grew more complex" in said and "--accept" in said
    assert json.loads(base.read_text())["complex"] == {"app/backend/shop.py::price": 18}

    assert quality.main(["quality.py", "--accept", "a known hard function"], repo) == 0
    assert json.loads(base.read_text())["accepted"]["reason"] == "a known hard function"
    assert "accepted" in capsys.readouterr().out

    monkeypatch.setattr(quality, "runner", Lizard([]))
    assert quality.main(["quality.py"], repo) == 0  # better: the baseline goes down
    assert json.loads(base.read_text()) == {
        "complex": {},
        "cognitive": {},
        "long_files": {},
        "duplicated_lines": 0,
        "limits": RECORD,
    }


def test_the_limit_is_crissps_or_the_projects_stricter_one_never_looser(repo, monkeypatch, capsys):  # E11-F1-01
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 14)]))
    suites(repo, {"paths": ["app"]})
    (repo / "crissp/testsuite/suites.json").write_text(
        json.dumps({"steps": [], "audit": {"quality": {"paths": ["app"]}}, "complexity": {"limits": {"ccn": 8}}})
    )
    assert quality.main(["quality.py"], repo) == 0
    report = json.loads((repo / "crissp/testsuite/results/quality.json").read_text())
    assert report["threshold"] == 8 and report["functions_over"] == 1
    suites(repo, {"paths": ["app"], "complexity": 30})
    assert quality.main(["quality.py"], repo) == 2
    assert "looser than crissp's 10" in capsys.readouterr().err


KNOT = (  # cognitive complexity 16: five nested ifs (1 + 2 + 3 + 4 + 5) and one boolean run
    "def knot(a):\n    if a:\n        if a:\n            if a:\n                if a:\n"
    "                    if a and a:\n                        return 1\n"
)


def long_file(lines: int) -> str:
    return "".join(f"x{n} = {n}\n" for n in range(lines))


def test_cognitive_complexity_and_long_files_are_held_by_the_ratchet_too(repo, monkeypatch, capsys):  # E11-F1-05
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard([]))
    (repo / "app/backend/knot.py").write_text(KNOT)
    (repo / "app/backend/big.py").write_text(long_file(501))
    assert quality.main(["quality.py"], repo) == 0
    said = capsys.readouterr().out
    assert "app/backend/knot.py::knot  cognitive complexity 16 (line 1)" in said
    assert "app/backend/big.py  501 code lines" in said
    base = json.loads((repo / "crissp/testsuite/quality-baseline.json").read_text())
    assert base["cognitive"] == {"app/backend/knot.py::knot": 16} and base["long_files"] == {"app/backend/big.py": 501}
    report = json.loads((repo / "crissp/testsuite/results/quality.json").read_text())
    assert report["limits"] == {"ccn": 10, "cognitive": 10, "file_lines": 400}

    (repo / "app/backend/big.py").write_text(long_file(502))
    (repo / "app/backend/knot2.py").write_text(KNOT)
    assert quality.main(["quality.py"], repo) == 1
    said = capsys.readouterr().out
    assert "REGRESSION app/backend/big.py grew longer: code lines 502, was 501" in said
    assert (
        "REGRESSION app/backend/knot2.py::knot is new and too hard to read: cognitive complexity 16 (at most 10)"
        in said
    )

    for name in ("big.py", "knot.py", "knot2.py"):
        (repo / "app/backend" / name).unlink()
    assert quality.main(["quality.py"], repo) == 0  # better: the baseline goes down
    base = json.loads((repo / "crissp/testsuite/quality-baseline.json").read_text())
    assert base["cognitive"] == {} and base["long_files"] == {}


def test_a_baseline_from_before_takes_the_new_measures_as_they_are(repo, monkeypatch, capsys):  # E11-F1-05
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard([]))
    base = repo / "crissp/testsuite/quality-baseline.json"
    base.write_text(json.dumps({"complex": {}, "duplicated_lines": 0}))
    (repo / "app/backend/knot.py").write_text(KNOT)
    assert quality.main(["quality.py"], repo) == 0
    assert "baseline set for: cognitive, long_files" in capsys.readouterr().out
    assert json.loads(base.read_text())["cognitive"] == {"app/backend/knot.py::knot": 16}


def test_a_python_file_that_does_not_parse_is_a_problem_never_a_pass(repo, monkeypatch, capsys):  # E11-F1-05
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard([]))
    (repo / "app/backend/broken.py").write_text("def f(:\n")
    assert quality.main(["quality.py"], repo) == 1
    assert "PROBLEM  app/backend/broken.py is not Python" in capsys.readouterr().out


def test_a_clean_part_is_recorded_and_stays_clean_even_against_accept(repo, monkeypatch, capsys):  # E11-F2-02
    suites(repo, {"paths": ["app"]})
    clean = repo / "crissp/testsuite/clean-paths.json"
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 18)]))
    assert quality.main(["quality.py"], repo) == 0
    assert json.loads(clean.read_text()) == {"clean": ["app/frontend"], "limits": NOW}
    assert "clean parts: app/frontend" in capsys.readouterr().out

    knot = Lizard([row("app/backend/shop.py", "price", 18), row("app/frontend/src/cart.js", "cart", 16)])
    monkeypatch.setattr(quality, "runner", knot)
    for call in (["quality.py"], ["quality.py", "--accept", "a deadline"]):
        assert quality.main(call, repo) == 1
        said = capsys.readouterr().out
        assert (
            "REGRESSION app/frontend/src/cart.js::cart is in app/frontend, a clean part, and a clean part stays clean"
            in said
        )

    monkeypatch.setattr(quality, "runner", Lizard([]))
    assert quality.main(["quality.py"], repo) == 0
    assert json.loads(clean.read_text())["clean"] == ["app"]  # all clean: the widest part holds the rest


def test_without_a_clean_part_nothing_is_written(repo, monkeypatch):  # E11-F2-02
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(
        quality, "runner", Lizard([row("app/backend/shop.py", "price", 18), row("app/frontend/src/cart.js", "c", 16)])
    )
    assert quality.main(["quality.py"], repo) == 0
    assert not (repo / "crissp/testsuite/clean-paths.json").exists()


def test_a_lizard_forgives_comment_is_a_problem_never_a_hidden_function(repo, monkeypatch, capsys):  # E11-F3-01
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard([]))
    (repo / "app/backend/knot.py").write_text("def knot(a):  # lizard forgives\n    return a\n")
    (repo / "app/frontend/src/all.js").write_text("// #lizard forgive global\nexport const a = 1;\n")
    assert quality.main(["quality.py"], repo) == 1
    said = capsys.readouterr().out
    assert "PROBLEM  app/backend/knot.py line 1: a lizard forgive comment hides code from the count; remove it" in said
    assert "PROBLEM  app/frontend/src/all.js line 1" in said


def test_a_lizard_that_misses_the_planted_knots_is_red_never_green_by_being_blind(repo, monkeypatch, capsys):
    """E11-F3-02: the quality step first proves it catches a planted knot in each language."""
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard(blind=True))
    assert quality.main(["quality.py"], repo) == 1
    said = capsys.readouterr().out
    assert "PROBLEM  canary not caught: a planted Python function of cyclomatic complexity 20" in said
    assert "PROBLEM  canary not caught: a planted TypeScript function" in said


def test_main_says_a_problem_and_a_wrong_call(repo, monkeypatch, capsys):
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard(code=1, err="uv: command not found"))
    assert quality.main(["quality.py"], repo) == 1
    assert "PROBLEM  lizard could not run" in capsys.readouterr().out
    assert quality.main(["quality.py", "--accept"], repo) == 2
    assert quality.main(["quality.py", "--accept", " "], repo) == 2
    (repo / "crissp/testsuite/suites.json").write_text("{")
    assert quality.main(["quality.py"], repo) == 2


def test_without_paths_there_is_nothing_to_measure(repo, monkeypatch, capsys):
    suites(repo, {"paths": ["web"]})
    monkeypatch.setattr(quality, "runner", Lizard())
    assert quality.main(["quality.py"], repo) == 0
    assert "Nothing to measure yet" in capsys.readouterr().out
    (repo / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": []}))
    assert quality.main(["quality.py"], repo) == 0  # no quality section: the defaults (app)


def test_the_runner_runs_the_command(tmp_path):
    assert quality.runner(["python3", "-c", "print('ok')"], tmp_path) == (0, "ok\n", "")
    assert quality.runner(["no-such-command-crissp"], tmp_path)[0] == 127


def test_a_deadline_past_its_date_is_red_while_a_function_is_above_its_ceiling(repo, monkeypatch, capsys):  # E11-F6-02
    (repo / "crissp/testsuite").mkdir(parents=True, exist_ok=True)
    steps = [{"ceiling": 30, "by": "2020-01-01"}, {"ceiling": 16, "by": "2099-01-01"}]
    suites = {"steps": [], "audit": {"quality": {"paths": ["app"]}}, "complexity": {"steps": steps}}
    (repo / "crissp/testsuite/suites.json").write_text(json.dumps(suites))
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 31)]))
    assert quality.main(["quality.py"], repo) == 1
    said = capsys.readouterr().out
    assert "OVERDUE  app/backend/shop.py::price is at 31, above 30: the step due 2020-01-01" in said
    assert "Not green: a deadline in suites.json complexity.steps has passed" in said
    report = json.loads((repo / "crissp/testsuite/results/quality.json").read_text())
    assert not report["ok"] and len(report["overdue"]) == 1
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 29)]))
    assert quality.main(["quality.py"], repo) == 0  # under the ceiling; the next step is not due yet
    assert "OVERDUE" not in capsys.readouterr().out


def test_cognitive_complexity_counts_against_a_deadline_too(repo, monkeypatch, capsys):  # E11-F6-02
    steps = [{"ceiling": 20, "by": "2020-01-01"}]
    (repo / "crissp/testsuite").mkdir(parents=True, exist_ok=True)
    suites = {"steps": [], "audit": {"quality": {"paths": ["app"]}}, "complexity": {"steps": steps}}
    (repo / "crissp/testsuite/suites.json").write_text(json.dumps(suites))
    nested = (
        "def knot(a, b):\n" + "".join(f"{'    ' * (n + 1)}if a > {n}:\n" for n in range(6)) + "    " * 7 + "return b\n"
    )
    (repo / "app/backend/knot.py").write_text(nested)
    monkeypatch.setattr(quality, "runner", Lizard([]))
    assert quality.main(["quality.py"], repo) == 1
    assert "OVERDUE  app/backend/knot.py::knot is at 21, above 20" in capsys.readouterr().out  # 1+2+…+6


# E12-F1-06: a product upgrades to stricter limits without going red on old code

NOW = {name: limit.hard for name, limit in sorted(quality.limits.CRISSP.items())}
RECORD = NOW | {"test_file_lines": 400}  # the quality baseline's record: its test files held at 400 (E11-F1-07)


def before_the_stricter_limits(repo):
    """The baselines a project's quality step wrote before E12-F1-04: no record of the limits (complexity 15, files
    500), nothing over them; app was clean."""
    (repo / "crissp/testsuite").mkdir(parents=True, exist_ok=True)
    base = {"complex": {}, "cognitive": {}, "long_files": {}, "duplicated_lines": 0}
    (repo / "crissp/testsuite/quality-baseline.json").write_text(json.dumps(base))
    (repo / "crissp/testsuite/clean-paths.json").write_text(json.dumps({"clean": ["app"]}))
    (repo / "app/backend/big.py").write_text(long_file(450))


def test_an_upgrade_to_stricter_limits_takes_in_what_was_within_the_old_ones_once(repo, monkeypatch, capsys):
    suites(repo, {"paths": ["app"]})
    before_the_stricter_limits(repo)
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 12)]))
    assert quality.main(["quality.py"], repo) == 0
    assert "took in what is over crissp's stricter limits, once" in capsys.readouterr().out
    base = json.loads((repo / "crissp/testsuite/quality-baseline.json").read_text())
    assert base["complex"] == {"app/backend/shop.py::price": 12} and base["long_files"] == {"app/backend/big.py": 450}
    assert base["limits"] == RECORD
    clean = json.loads((repo / "crissp/testsuite/clean-paths.json").read_text())
    assert clean == {"clean": ["app/frontend"], "limits": NOW}  # narrowed to the part still clean, once

    assert quality.main(["quality.py"], repo) == 0  # held, and nothing more to take in
    assert "baseline: held" not in capsys.readouterr().out
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 13)]))
    assert quality.main(["quality.py"], repo) == 1
    assert "REGRESSION app/backend/shop.py::price grew more complex: cyclomatic complexity 13, was 12" in (
        capsys.readouterr().out
    )
    newer = Lizard([row("app/backend/shop.py", "price", 12), row("app/backend/shop.py", "tax", 11)])
    monkeypatch.setattr(quality, "runner", newer)
    assert quality.main(["quality.py"], repo) == 1
    assert "app/backend/shop.py::tax is new and too complex: cyclomatic complexity 11 (at most 10)" in (
        capsys.readouterr().out
    )


def test_a_take_in_never_holds_what_was_over_the_old_limits_and_a_red_run_writes_nothing(repo, monkeypatch, capsys):
    suites(repo, {"paths": ["app"]})
    before_the_stricter_limits(repo)
    monkeypatch.setattr(quality, "runner", Lizard([row("app/backend/shop.py", "price", 16)]))
    assert quality.main(["quality.py"], repo) == 1
    assert "app/backend/shop.py::price is new and too complex: cyclomatic complexity 16" in capsys.readouterr().out
    assert "limits" not in json.loads((repo / "crissp/testsuite/quality-baseline.json").read_text())


def test_every_baseline_the_step_writes_records_its_limits(repo, monkeypatch):
    suites(repo, {"paths": ["app"]})
    monkeypatch.setattr(quality, "runner", Lizard([]))
    assert quality.main(["quality.py"], repo) == 0
    assert json.loads((repo / "crissp/testsuite/quality-baseline.json").read_text())["limits"] == RECORD
    assert json.loads((repo / "crissp/testsuite/clean-paths.json").read_text()) == {"clean": ["app"], "limits": NOW}
    assert quality.main(["quality.py", "--accept", "a reason"], repo) == 0
    assert json.loads((repo / "crissp/testsuite/quality-baseline.json").read_text())["limits"] == RECORD
