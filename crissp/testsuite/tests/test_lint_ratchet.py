"""F-152: a project that already has code can switch the frontend lint on. `frontend_lint --baseline` writes what is
found now into crissp/testsuite/lint-baseline.json (per file its sha256 and its findings per rule); from then on an
unchanged file may keep up to its counts, a new or changed file is clean, and a green run with fewer findings shrinks
the baseline. It never grows. npm and the tools are stand-ins (test_frontend_lint.Npm): no test reaches the network."""

import json
import sys
from pathlib import Path

import pytest
from gitrepo import git
from test_frontend_lint import Npm

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import baseline_limits
import frontend_lint
import lint_ratchet

OLD = {"src/old.js": ["no-undef", "no-undef", "no-empty"], "src/a.css": ["block-no-empty"]}


@pytest.fixture
def shop(tmp_path):
    front = tmp_path / "app/frontend"
    (front / "src").mkdir(parents=True)
    (front / "package.json").write_text("{}\n")
    for name in ("old.js", "clean.js", "a.css"):
        (front / "src" / name).write_text(f"/* {name} */\n")
    return tmp_path


def lint(root: Path, found: dict, *flags: str) -> int:
    return frontend_lint.main(
        [*flags, "app/frontend"],
        {"CRISSP_CACHE": str(root / "cache"), "CRISSP_ROOT": str(root)},
        run=Npm(found=found),
        which=lambda name: name,
        cwd=root,
    )


def baseline(root: Path) -> dict:
    return json.loads((root / lint_ratchet.BASELINE).read_text())["folders"]["app/frontend"]["files"]


def test_without_a_baseline_every_finding_blocks_and_the_baseline_switches_the_lint_on(shop, capsys):
    assert lint(shop, OLD) == 1
    assert "Found 4 errors." in capsys.readouterr().out
    assert lint(shop, OLD, "--baseline") == 0
    assert "baseline written for app/frontend: 4 findings in 2 files" in capsys.readouterr().out
    written = baseline(shop)
    assert written["src/old.js"]["rules"] == {"no-empty": 1, "no-undef": 2}
    assert written["src/old.js"]["sha256"] == lint_ratchet.digest(shop / "app/frontend/src/old.js")
    assert "src/clean.js" not in written
    assert lint(shop, OLD) == 0
    assert "nothing blocks; 4 more known in the baseline" in capsys.readouterr().out
    assert lint(shop, OLD, "--baseline") == 1  # it only shrinks
    assert "has a baseline already, and it only shrinks" in capsys.readouterr().out


def test_one_more_finding_of_a_rule_in_an_unchanged_file_blocks(shop, capsys):
    assert lint(shop, OLD, "--baseline") == 0
    more = {**OLD, "src/old.js": [*OLD["src/old.js"], "no-undef"]}  # say, a crissp update whose rule finds more
    assert lint(shop, more) == 1
    out = capsys.readouterr().out
    assert "(3 of no-undef, the baseline allows 2)" in out and "no-empty" not in out.split("Found")[0]
    assert "Found 3 errors; 2 more known in the baseline" in out


def test_a_new_or_changed_file_is_clean(shop, capsys):
    assert lint(shop, OLD, "--baseline") == 0
    (shop / "app/frontend/src/old.js").write_text("/* touched */\n")
    assert lint(shop, OLD) == 1
    assert "[no-undef] (a changed file is clean)" in capsys.readouterr().out
    (shop / "app/frontend/src/old.js").write_text("/* old.js */\n")
    (shop / "app/frontend/src/new.js").write_text("x\n")
    assert lint(shop, {**OLD, "src/new.js": ["no-undef"]}) == 1
    assert "src/new.js:1:2: error: m [no-undef] (a new file is clean)" in capsys.readouterr().out


def test_fewer_findings_shrink_the_baseline_and_it_never_grows_back(shop, capsys):
    assert lint(shop, OLD, "--baseline") == 0
    assert lint(shop, {"src/old.js": ["no-undef"]}) == 0  # one no-undef and the no-empty fixed, a.css clean
    assert "it shrank, commit crissp/testsuite/lint-baseline.json" in capsys.readouterr().out
    assert baseline(shop) == {
        "src/old.js": {"sha256": lint_ratchet.digest(shop / "app/frontend/src/old.js"), "rules": {"no-undef": 1}}
    }
    assert lint(shop, {"src/old.js": ["no-undef", "no-undef"]}) == 1  # the fixed one cannot come back
    before = (shop / lint_ratchet.BASELINE).read_text()
    assert lint(shop, {"src/old.js": ["no-undef"]}) == 0
    assert (shop / lint_ratchet.BASELINE).read_text() == before  # nothing moved: the file stays as it is
    assert lint(shop, {}) == 0
    assert baseline(shop) == {}


def test_no_baseline_is_written_from_a_lint_that_could_not_run(shop, capsys):
    assert (
        frontend_lint.main(
            ["--baseline", "app/frontend"],
            {"CRISSP_CACHE": str(shop / "cache"), "CRISSP_ROOT": str(shop)},
            run=Npm(fail={"eslint"}),
            which=lambda name: name,
            cwd=shop,
        )
        == 1
    )
    assert "no baseline written: the lint must run first" in capsys.readouterr().out
    assert not (shop / lint_ratchet.BASELINE).exists()


def test_a_partial_run_judges_its_files_and_leaves_the_baseline_alone(shop):
    front = shop / "app/frontend"
    known = lint_ratchet.baseline_of(front, [{"file": "src/old.js", "rule": "no-undef"}] * 2)
    one = [{"file": "src/old.js", "rule": "no-undef"}]
    assert lint_ratchet.judge(front, one, known, complete=False) == ([], 1, None)
    assert lint_ratchet.judge(front, one, known, complete=True)[2]["files"]["src/old.js"]["rules"] == {"no-undef": 1}


def test_the_project_is_crissp_root_else_the_git_repository_else_the_folder(tmp_path):
    folder = tmp_path / "app/frontend"
    folder.mkdir(parents=True)
    assert lint_ratchet.root_of(folder, {"CRISSP_ROOT": str(tmp_path)}) == tmp_path.resolve()
    assert lint_ratchet.root_of(folder, {}) == folder.resolve()
    git(tmp_path, "init", "-q")
    assert lint_ratchet.root_of(folder, {}) == tmp_path.resolve()
    assert lint_ratchet.key_of(folder, tmp_path.resolve()) == "app/frontend"
    assert lint_ratchet.key_of(tmp_path, tmp_path.resolve()) == "."
    assert lint_ratchet.key_of(tmp_path, folder.resolve()) == tmp_path.resolve().as_posix()


def test_a_baseline_that_is_not_an_object_names_nothing(tmp_path):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / lint_ratchet.BASELINE).write_text("[]\n")
    assert lint_ratchet.load(tmp_path) == {}
    assert lint_ratchet.digest(tmp_path / "gone.js") == ""


def test_before_a_commit_only_the_staged_files_are_linted_and_the_baseline_stays(shop, tmp_path):
    """F-154: with the hook's staged list only those files go to the tools; the baseline is judged for them and never
    shrunk from a part of the folder."""
    assert lint(shop, OLD, "--baseline") == 0
    before = (shop / lint_ratchet.BASELINE).read_text()
    staged = tmp_path / "staged"
    staged.write_text("app/frontend/src/clean.js\n")
    npm = Npm(found={"src/clean.js": []})
    env = {"CRISSP_CACHE": str(shop / "cache"), "CRISSP_ROOT": str(shop), "CRISSP_STAGED": str(staged)}
    assert frontend_lint.main(["app/frontend"], env, run=npm, which=lambda n: n, cwd=shop) == 0
    linted = [argv[-1] for tool, argv, _ in npm.calls if tool == "eslint"]
    assert linted == ["src/clean.js"] and [t for t, _, _ in npm.calls] == ["eslint"]  # no staged CSS: no stylelint
    assert (shop / lint_ratchet.BASELINE).read_text() == before  # src/old.js's findings were not seen, nor dropped


def test_a_folder_holds_its_files_and_its_functions_side_by_side_and_each_writer_keeps_the_other(shop, capsys):
    """One folder linted for its scripts and its Python (crissp's own "."): the ratchet's "files" and ruff_hold's
    "functions" are two parts of one entry; each is written, shrunk and refused on its own part only."""
    functions = {"shop.py::Shop.open": {"C901": 1}}
    lint_ratchet.put(shop, "app/frontend", "functions", functions)
    assert lint(shop, OLD) == 1  # functions alone switch no file ratchet on: every finding blocks
    assert lint(shop, OLD, "--baseline") == 0  # the files part is written next to the functions
    assert lint(shop, OLD, "--baseline") == 1  # and once only
    assert lint(shop, {"src/old.js": ["no-undef"]}) == 0  # shrinks the files part
    entry = lint_ratchet.load(shop)["app/frontend"]
    assert entry["functions"] == functions and list(entry["files"]) == ["src/old.js"]
    lint_ratchet.put(shop, "app/frontend", "functions", {})
    assert lint_ratchet.load(shop)["app/frontend"]["files"] == entry["files"]
    assert lint_ratchet.part(lint_ratchet.load(shop), "app/frontend", "files") == entry["files"]
    assert lint_ratchet.part({}, "app/frontend", "files") is None


def test_the_per_function_limits_are_the_commit_hooks_outside_a_clean_part_and_count_inside_one(shop, capsys):
    """E11-F1-06 (F-207, D-06): an old knot never blocks a one-line fix elsewhere in its file. ESLint's limits that
    lib/touch.py judges per function (complexity, cognitive complexity, length, parameters) are left to it and to the
    quality ratchet outside the parts clean-paths.json names; inside a clean part they count like any rule."""
    knots = {"src/old.js": ["complexity", "sonarjs/cognitive-complexity", "max-lines-per-function"]}
    assert lint(shop, knots) == 0  # no baseline at all, and still green: the hook judges these per function
    assert "3 findings of the limits per function are judged per function" in capsys.readouterr().out
    assert lint(shop, {"src/old.js": ["complexity", "no-nested-ternary"]}) == 1  # any other rule blocks as before
    (shop / lint_ratchet.CLEAN).parent.mkdir(parents=True, exist_ok=True)
    (shop / lint_ratchet.CLEAN).write_text(json.dumps({"clean": ["app/frontend/src"]}))
    assert lint(shop, knots) == 1  # a clean part stays clean
    assert lint_ratchet.clean_parts(shop / "nowhere") == []


def test_the_rules_a_newer_crissp_brings_are_taken_into_a_baseline_once(shop, capsys):
    """E11-F1-06 (F-207): a baseline written before crissp's readable-code rules would make every unchanged file with
    a nested ternary red after an upgrade. --take-in (crissp repair) adds those rules' findings of the files as they
    are, once, and says so in the folder's "rules"; after that a changed file is clean as before."""
    assert lint(shop, OLD, "--baseline") == 0
    lint_ratchet.put(shop, "app/frontend", "rules", None)  # a baseline from before the new rules
    assert lint_ratchet.untaken(lint_ratchet.load(shop), "app/frontend") == sorted(lint_ratchet.TAKEN_IN)
    now = {**OLD, "src/old.js": [*OLD["src/old.js"], "no-nested-ternary"], "src/clean.js": ["no-else-return"]}
    assert lint(shop, now) == 1  # the upgrade turned it red
    assert lint(shop, {**now, "src/clean.js": ["no-undef"]}, "--take-in") == 1  # only the new rules are taken in
    assert "no-undef is no rule a newer crissp brings" in capsys.readouterr().out
    assert lint(shop, now, "--take-in") == 0
    assert "took in 2 finding(s) of the rules crissp brings" in capsys.readouterr().out
    assert lint_ratchet.untaken(lint_ratchet.load(shop), "app/frontend") == []
    assert lint(shop, now) == 0
    assert lint(shop, now, "--take-in") == 1  # once
    (shop / "app/frontend/src/clean.js").write_text("changed\n")
    assert lint(shop, now) == 1  # a changed file is clean
    assert lint_ratchet.untaken({}, "app/frontend") == []  # no baseline yet: --baseline, not --take-in


def test_a_fresh_baseline_names_the_rules_it_holds(shop):
    assert lint(shop, OLD, "--baseline") == 0
    assert lint_ratchet.load(shop)["app/frontend"]["rules"] == sorted(lint_ratchet.TAKEN_IN)


def test_take_in_needs_a_baseline_and_a_lint_that_ran(shop, capsys):
    assert lint(shop, OLD, "--take-in") == 1
    assert "app/frontend has no baseline yet: crissp lint --baseline" in capsys.readouterr().out
    assert lint(shop, OLD, "--baseline") == 0
    failing = frontend_lint.main(
        ["--take-in", "app/frontend"],
        {"CRISSP_CACHE": str(shop / "cache"), "CRISSP_ROOT": str(shop)},
        run=Npm(fail={"eslint"}),
        which=lambda name: name,
        cwd=shop,
    )
    assert failing == 1  # nothing is taken in from half a lint
    assert "nothing taken in: the lint must run first" in capsys.readouterr().out


def test_a_file_changed_since_its_entry_takes_nothing_in(shop):
    front = shop / "app/frontend"
    files = {"src/old.js": {"sha256": "before", "rules": {"no-undef": 1}}}
    found = [{"file": "src/old.js", "rule": "no-nested-ternary"}, {"file": "src/a.css", "rule": "selector-max-id"}]
    assert lint_ratchet.take_in(front, found, files) == {
        "src/a.css": {"sha256": lint_ratchet.digest(front / "src/a.css"), "rules": {"selector-max-id": 1}},
        "src/old.js": files["src/old.js"],
    }


# E12-F1-06: a product upgrades to stricter limits without going red on old code

NOW = baseline_limits.held(Path("/nowhere"))  # crissp's own: no suites.json there


def test_a_fresh_baseline_records_the_limits_it_was_taken_at(shop):
    assert lint(shop, OLD, "--baseline") == 0
    assert lint_ratchet.load(shop)["app/frontend"]["limits"] == {"files": NOW}
    assert lint_ratchet.limits_untaken(lint_ratchet.load(shop), "app/frontend", "files", NOW) is False


def test_the_first_complete_run_at_stricter_limits_takes_in_the_limit_rules_findings_once(shop, capsys):
    assert lint(shop, OLD, "--baseline") == 0
    lint_ratchet.put(shop, "app/frontend", "limits", None)  # taken at the limits before E12-F1-04
    now = {**OLD, "src/old.js": [*OLD["src/old.js"], "max-depth"], "src/a.css": ["block-no-empty", "max-nesting-depth"]}
    assert lint(shop, {**now, "src/clean.js": ["no-undef"]}) == 1  # another rule is never taken in
    assert "no-undef is no rule a newer crissp brings" in capsys.readouterr().out
    assert "limits" not in lint_ratchet.load(shop)["app/frontend"]
    assert lint(shop, now) == 0
    assert "took in 2 finding(s) of the rules crissp brings and its stricter limits, once" in capsys.readouterr().out
    entry = lint_ratchet.load(shop)["app/frontend"]
    assert entry["limits"] == {"files": NOW} and entry["files"]["src/old.js"]["rules"]["max-depth"] == 1
    more = {**now, "src/old.js": [*now["src/old.js"], "max-depth"]}
    assert lint(shop, more) == 1  # taken in once: one more is red
    assert "(2 of max-depth, the baseline allows 1)" in capsys.readouterr().out


def test_the_record_of_one_part_leaves_the_other_parts_record_as_it_is(tmp_path):
    lint_ratchet.record_limits(tmp_path, ".", "functions", {"ccn": 10})
    lint_ratchet.record_limits(tmp_path, ".", "files", {"ccn": 12})
    assert lint_ratchet.load(tmp_path)["."]["limits"] == {"functions": {"ccn": 10}, "files": {"ccn": 12}}
    assert lint_ratchet.recorded_limits(lint_ratchet.load(tmp_path), "app", "files") is None
