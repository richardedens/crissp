"""crissp/testsuite/lib/limits.py (E11-F1-01): crissp's limits for readable code in one place. A project may make them
stricter in suites.json `complexity`, never looser: a looser value is a mistake in the configuration, whoever approves it."""

import ast
import importlib.util
import json
import re
import runpy
import sys
import tomllib
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
spec = importlib.util.spec_from_file_location("limits_under_test", LIB / "limits.py")
limits = importlib.util.module_from_spec(spec)
spec.loader.exec_module(limits)


def test_every_limit_has_a_target_below_its_hard_limit_and_says_what_it_measures():
    assert {"ccn", "cognitive", "nloc", "nesting", "params", "file_lines", "component_lines"} <= set(limits.CRISSP)
    for name, limit in limits.CRISSP.items():
        assert 0 < limit.target <= limit.hard, name
        assert limit.what.strip(), name
    assert limits.CRISSP["ccn"] == limits.Limit(10, 10, limits.CRISSP["ccn"].what)
    assert limits.CRISSP["nloc"].hard == 50 and limits.CRISSP["component_lines"].hard == 150
    # E11-F1-04: stylelint's limits: nesting 3, compound selectors 4, specificity 0,4,0 (an id never)
    assert [limits.CRISSP[k].hard for k in ("css_nesting", "css_compound", "css_specificity")] == [3, 4, 4]


def test_without_a_block_crissps_limits_hold_and_a_touched_function_must_get_simpler():
    conf = limits.parse(None)
    assert conf == {"limits": dict(limits.CRISSP), "on_touch": "simpler", "steps": []}
    assert limits.hard(conf, "ccn") == 10


def test_a_project_may_make_a_limit_stricter_and_its_target_follows():
    conf = limits.parse({"limits": {"ccn": 8, "nloc": 30}, "on_touch": "strict"})
    assert limits.hard(conf, "ccn") == 8 and conf["limits"]["ccn"].target == 8
    assert conf["limits"]["nloc"] == limits.Limit(30, 30, limits.CRISSP["nloc"].what)  # target never above the hard
    assert conf["on_touch"] == "strict"
    assert limits.hard(conf, "params") == limits.CRISSP["params"].hard  # the rest stays crissp's


def test_the_old_quality_setting_tightens_the_complexity_but_never_loosens_it():
    assert limits.hard(limits.parse(None, legacy_ccn=9), "ccn") == 9
    assert limits.hard(limits.parse({"limits": {"ccn": 7}}, legacy_ccn=8), "ccn") == 7  # the stricter wins
    with pytest.raises(limits.LimitsError, match=r"audit\.quality\.complexity 20 is looser than crissp's 10"):
        limits.parse(None, legacy_ccn=20)


@pytest.mark.parametrize(
    "block, message",
    [
        ([], "complexity must be an object"),
        ({"limit": {}}, "unknown field(s) limit"),
        ({"limits": []}, "limits must be an object"),
        ({"limits": {"speed": 3}}, "unknown limit speed"),
        ({"limits": {"ccn": 11}}, "ccn 11 is looser than crissp's 10: a project may only make a limit stricter"),
        ({"limits": {"ccn": 0}}, "ccn must be a whole number of at least 1"),
        ({"limits": {"ccn": True}}, "ccn must be a whole number of at least 1"),
        ({"limits": {"ccn": 9.5}}, "ccn must be a whole number of at least 1"),
        ({"on_touch": "lenient"}, "on_touch must be simpler or strict"),
    ],
)
def test_a_looser_or_wrong_value_says_what_and_why(block, message):
    with pytest.raises(limits.LimitsError) as wrong:
        limits.parse(block)
    assert message in str(wrong.value)


def test_the_command_line_prints_the_limits_that_hold_for_the_project(tmp_path, monkeypatch, capsys):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"complexity": {"limits": {"ccn": 8}}}))
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert limits.main(["limits.py"]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said["on_touch"] == "simpler"
    assert said["limits"]["ccn"] == {"target": 8, "hard": 8, "what": limits.CRISSP["ccn"].what}
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"complexity": {"limits": {"ccn": 30}}}))
    assert limits.main(["limits.py"]) == 2
    assert "looser than crissp's 10" in capsys.readouterr().err
    assert limits.main(["limits.py", "extra"]) == 2


def test_run_as_a_script_it_exits_with_mains_answer(tmp_path, monkeypatch):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text("{}")
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    monkeypatch.setattr(sys, "argv", ["limits.py"])
    with pytest.raises(SystemExit) as done:
        runpy.run_path(str(LIB / "limits.py"), run_name="__main__")
    assert done.value.code == 0


def test_positional_parameters_have_their_own_limit_of_four():
    """E11-F1-02: ruff's max-positional-args (PLR0917) reads its number from here, like every other threshold."""
    assert limits.CRISSP["positional"].hard == 4 and limits.CRISSP["positional"].target <= 4
    assert limits.CRISSP["positional"].hard <= limits.CRISSP["params"].hard


def test_deadlines_are_steps_down_each_a_ceiling_by_a_date_in_their_order():  # E11-F6-02
    conf = limits.parse({"steps": [{"ceiling": 30, "by": "2027-06-01"}, {"ceiling": 50, "by": "2027-01-01"}]})
    assert conf["steps"] == [{"ceiling": 50, "by": "2027-01-01"}, {"ceiling": 30, "by": "2027-06-01"}]
    assert limits.parse(None)["steps"] == []
    assert limits.next_step(conf["steps"], "2026-12-11") == {"ceiling": 50, "by": "2027-01-01"}
    assert limits.next_step(conf["steps"], "2027-01-01") == {"ceiling": 50, "by": "2027-01-01"}  # due on its day
    assert limits.next_step(conf["steps"], "2027-07-01") is None
    assert limits.passed(conf["steps"], "2027-01-01") is None
    assert limits.passed(conf["steps"], "2027-07-01") == {"ceiling": 30, "by": "2027-06-01"}  # the strictest passed
    assert limits.step_text({"ceiling": 30, "by": "2027-06-01"}) == "nothing above 30 by 2027-06-01"


@pytest.mark.parametrize(
    "steps, message",
    [
        ({"ceiling": 50}, "steps must be a list"),
        ([{"ceiling": 50}], "steps[0] must be {ceiling, by}"),
        ([{"ceiling": 50, "by": "2027-01-01", "why": "x"}], "steps[0] must be {ceiling, by}"),
        (["50"], "steps[0] must be {ceiling, by}"),
        ([{"ceiling": "50", "by": "2027-01-01"}], "steps[0].ceiling must be a whole number"),
        ([{"ceiling": 9, "by": "2027-01-01"}], "steps[0].ceiling 9 is under the limits (10)"),
        ([{"ceiling": 50, "by": "next year"}], "steps[0].by must be a date, YYYY-MM-DD"),
        ([{"ceiling": 50, "by": "2027-02-30"}], "steps[0].by must be a date, YYYY-MM-DD"),
        ([{"ceiling": 50, "by": 20270101}], "steps[0].by must be a date, YYYY-MM-DD"),
    ],
)
def test_a_wrong_step_says_what(steps, message):  # E11-F6-02
    with pytest.raises(limits.LimitsError) as wrong:
        limits.parse({"steps": steps})
    assert message in str(wrong.value)


def test_a_step_may_only_come_down_or_forward():  # E11-F6-02
    was = [{"ceiling": 50, "by": "2027-01-01"}, {"ceiling": 30, "by": "2027-06-01"}]
    assert limits.tightened(was, was)
    assert limits.tightened(was, [{"ceiling": 40, "by": "2026-12-31"}, {"ceiling": 30, "by": "2027-06-01"}])
    assert limits.tightened(was, [*was, {"ceiling": 16, "by": "2028-01-01"}])  # one more step
    assert not limits.tightened(was, [{"ceiling": 50, "by": "2027-02-01"}, was[1]])  # a later date
    assert not limits.tightened(was, [{"ceiling": 60, "by": "2027-01-01"}, was[1]])  # a higher ceiling
    assert not limits.tightened(was, was[1:])  # a step dropped


# --- E12-F1-04 (D-08 (1)): one source of limits, the stricter of the standard's and crissp's ---

THRESHOLDS = LIB.parents[1] / "standards" / "thresholds.toml"
REPO = LIB.parents[2]


def test_the_limits_are_the_standards_thresholds_the_stricter_of_both():
    hard = {name: limit.hard for name, limit in limits.CRISSP.items()}
    assert {k: hard[k] for k in ("ccn", "cognitive", "nloc", "params", "nesting", "file_lines")} == {
        "ccn": 10,
        "cognitive": 10,
        "nloc": 50,
        "params": 4,
        "nesting": 3,
        "file_lines": 400,
    }
    assert {k: hard[k] for k in ("component_lines", "props", "hooks", "jsx_depth")} == {
        "component_lines": 150,
        "props": 8,
        "hooks": 5,
        "jsx_depth": 5,
    }
    toml = tomllib.loads(THRESHOLDS.read_text())
    for name, (table, key, _) in limits.WHERE.items():
        ceiling, target = limits.TABLES[table]
        assert hard[name] == dig(toml, ceiling)[key], name
        assert limits.CRISSP[name].target == dig(toml, target)[key], name
    assert set(limits.WHERE) == set(limits.CRISSP)


def dig(toml: dict, dotted: str) -> dict:
    for part in dotted.split("."):
        toml = toml[part]
    return toml


def test_limits_py_holds_no_number_of_its_own():
    """Every number limits.py has is an exit code or an index (parents[2]); a limit is thresholds.toml's."""
    tree = ast.parse((LIB / "limits.py").read_text())
    beside = {id(n) for node in ast.walk(tree) if isinstance(node, ast.Return | ast.Subscript) for n in ast.walk(node)}
    numbers = [n for n in ast.walk(tree) if isinstance(n, ast.Constant) and type(n.value) in (int, float)]
    assert [n.value for n in numbers if id(n) not in beside and n.value not in (0, 1)] == []


def test_a_threshold_file_without_a_limit_or_with_a_target_above_it_is_refused(tmp_path):
    whole = THRESHOLDS.read_text()
    missing = tmp_path / "missing.toml"
    missing.write_text(re.sub(r"(?m)^cyclomatic = 10\n", "", whole, count=1))
    with pytest.raises(limits.LimitsError, match=r"complexity\.ceiling has no cyclomatic"):
        limits.from_thresholds(missing)
    above = tmp_path / "above.toml"
    toml = tomllib.loads(whole)
    toml["complexity"]["target"]["function_lines"] = 51
    above.write_text(dump(toml))
    with pytest.raises(limits.LimitsError, match="function_lines: the target 51 is above the ceiling 50"):
        limits.from_thresholds(above)
    assert limits.from_thresholds(THRESHOLDS) == limits.CRISSP


def dump(toml: dict, prefix: str = "") -> str:
    """A small TOML writer for the test's tables of whole numbers."""
    lines = [f"{k} = {v}" for k, v in toml.items() if type(v) is int]
    out = (f"[{prefix}]\n" if prefix and lines else "") + "".join(line + "\n" for line in lines)
    for k, v in toml.items():
        if isinstance(v, dict):
            out += dump(v, f"{prefix}.{k}" if prefix else k)
    return out


def test_the_component_rule_of_the_standard_names_the_limits_that_hold():
    rule = (LIB.parents[1] / "standards" / "05-frontend.md").read_text()
    hard = {name: limit.hard for name, limit in limits.CRISSP.items()}
    said = f"≤ {hard['component_lines']} lines per component, ≤ {hard['props']} props, ≤ {hard['hooks']} hooks, JSX "
    assert said + f"depth ≤ {hard['jsx_depth']}" in " ".join(rule.split())


@pytest.mark.parametrize("doc", ["crissp/CRISSP.md", "crissp/CLAUDE.md", "crissp/template/crissp/CLAUDE.md"])
def test_the_agreements_state_the_limits_that_hold(doc):
    text = " ".join((REPO / doc).read_text().split())
    hard = {name: limit.hard for name, limit in limits.CRISSP.items()}
    target = {name: limit.target for name, limit in limits.CRISSP.items()}
    said = (
        f"complexity at most {hard['ccn']}, cognitive complexity at most {hard['cognitive']}, at most "
        f"{hard['nloc']} lines (aim for {target['nloc']}), nesting at most {hard['nesting']}, at most "
        f"{hard['params']} parameters (more: one typed object"
    )
    assert said in text, doc
    assert (
        f"a file at most {hard['file_lines']} code lines, a React component one job and at most "
        + (f"{hard['component_lines']} lines")
        in text
    ), doc


def test_the_skill_and_the_readme_state_the_limits_that_hold():
    hard = {name: limit.hard for name, limit in limits.CRISSP.items()}
    for skill in ("crissp/template/agents/skills/crissp/SKILL.md", ".agents/skills/crissp/SKILL.md"):
        text = " ".join((REPO / skill).read_text().split())
        assert (
            f"A function at most complexity {hard['ccn']}, cognitive complexity {hard['cognitive']}, "
            + (f"{hard['nloc']} lines, nesting {hard['nesting']}, {hard['params']} parameters")
            in text
        ), skill
    readme = (REPO / "README.md").read_text()
    assert f"| {hard['file_lines']} code lines, {hard['component_lines']} lines and one job |" in readme
