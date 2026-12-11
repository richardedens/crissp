"""E11-F1-03, E11-F1-04: the ESLint and stylelint configurations hold crissp's limits (lib/limits.py), the frontend-lint
kit a project's frontend is linted with and crissp's own. The numbers come from limits.py: each configuration names them
in one LIMITS object that these tests hold equal to it, and lint/planted.py plants code one over each limit, which the
lint step lints with the real tools (red when a rule is missing, off or looser). Here the tools are stand-ins."""

import json
import re
import sys
from pathlib import Path

import pytest
from test_frontend_lint import Npm

TESTSUITE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TESTSUITE / "lib"))
sys.path.insert(0, str(TESTSUITE / "lint"))
import frontend_lint
import limits
import planted

KIT = TESTSUITE / "frontend-lint"
OWN = TESTSUITE / "lint"
HARD = {name: limit.hard for name, limit in limits.CRISSP.items()}
ESLINT = ("ccn", "cognitive", "nesting", "nloc", "file_lines", "statements", "params", "nested_callbacks")
REACT = ("component_lines", "jsx_depth")
STYLELINT = ("css_nesting", "css_compound", "css_specificity")


def named(config: Path) -> dict[str, int]:
    """The LIMITS object a configuration names its numbers in, as a dict."""
    found = re.search(r"^const LIMITS = (\{[^}]*\});$", config.read_text(), re.MULTILINE)
    assert found, f"{config.name} names its limits in one LIMITS object"
    return json.loads(re.sub(r"(\w+):", r'"\1":', found.group(1)))


@pytest.mark.parametrize(
    ("config", "names"),
    [
        (KIT / "eslint.config.mjs", ESLINT + REACT),
        (OWN / "eslint.config.js", ESLINT),
        (KIT / "stylelint.config.mjs", STYLELINT),
        (OWN / "stylelint.config.mjs", STYLELINT),
    ],
)
def test_every_configuration_holds_crissps_hard_limits(config, names):
    assert named(config) == {name: HARD[name] for name in names}


ESLINT_RULES = (
    'complexity: ["error", LIMITS.ccn]',
    '"sonarjs/cognitive-complexity": ["error", LIMITS.cognitive]',
    '"max-depth": ["error", LIMITS.nesting]',
    '"max-lines": ["error", { max: LIMITS.file_lines, skipBlankLines: true, skipComments: true }]',
    '"max-statements": ["error", LIMITS.statements]',
    '"max-nested-callbacks": ["error", LIMITS.nested_callbacks]',
    '"no-nested-ternary": "error"',
    '"no-else-return": ["error", { allowElseIf: false }]',
    'rules: { "max-lines-per-function": "off", "max-statements": "off" }',  # tests: long, never branchy
)
KIT_RULES = (
    '"max-params": "off"',
    '"@typescript-eslint/max-params": ["error", { max: LIMITS.params }]',
    '"react/jsx-max-depth": ["error", { max: LIMITS.jsx_depth }]',
    '"react/no-multi-comp": ["error", { ignoreStateless: true }]',
    'files: ["**/*.tsx"]',
    "functionLines(LIMITS.component_lines)",
    'const TESTS = ["**/*.test.{js,jsx,ts,tsx}"]',
)


def test_eslint_holds_every_measure_by_its_limit_and_tests_may_be_long_but_never_branchy():
    for config in (KIT / "eslint.config.mjs", OWN / "eslint.config.js"):
        text = config.read_text()
        assert [rule for rule in ESLINT_RULES if rule not in text] == [], config.name
        assert "skipBlankLines: true, skipComments: true, IIFEs: true" in text, config.name
    kit = (KIT / "eslint.config.mjs").read_text()
    assert [rule for rule in KIT_RULES if rule not in kit] == []
    own = (OWN / "eslint.config.js").read_text()
    assert '"max-params": ["error", LIMITS.params]' in own and 'const TESTS = ["**/*.test.js"]' in own


def test_stylelint_holds_nesting_and_specificity_and_never_an_id():
    for config in (KIT / "stylelint.config.mjs", OWN / "stylelint.config.mjs"):
        text = config.read_text()
        for rule in (
            '"max-nesting-depth": LIMITS.css_nesting',
            '"selector-max-compound-selectors": LIMITS.css_compound',
            '"selector-max-id": 0',
            '"selector-max-specificity": `0,${LIMITS.css_specificity},0`',
        ):
            assert rule in text, (config.name, rule)


def lines(source: str) -> int:
    return len([line for line in source.splitlines() if line.strip()])


def plant(plants: list, file: str):
    return next(p for p in plants if p.file == file)


def test_the_planted_code_is_one_over_each_limit_and_the_limit_itself_stays_green():
    kit = planted.plants("frontend")
    assert lines(plant(kit, "Big.tsx").source) == HARD["component_lines"] + 1 and plant(kit, "Big.tsx").red
    assert lines(plant(kit, "Fits.tsx").source) == HARD["component_lines"] and not plant(kit, "Fits.tsx").red
    assert lines(plant(kit, "long.ts").source) == HARD["nloc"] + 1
    assert lines(plant(kit, "file.ts").source) == HARD["file_lines"] + 1
    assert plant(kit, "branchy.ts").source.count("if (") == HARD["ccn"]  # its own path and 15 more: 16
    assert plant(kit, "simple.ts").source.count("if (") == HARD["ccn"] - 1 and not plant(kit, "simple.ts").red
    assert plant(kit, "deep.ts").source.count("if (") == HARD["nesting"] + 1
    assert plant(kit, "Deep.tsx").source.count("<div>") == HARD["jsx_depth"] + 2  # the root and 7 below it
    assert plant(kit, "params.ts").source.split("(", 1)[1].split(")")[0].count(",") == HARD["params"]  # 7 of them
    assert plant(kit, "callbacks.ts").source.count("=> {") == HARD["nested_callbacks"] + 1
    assert plant(kit, "statements.ts").source.count(";") > HARD["statements"]
    flat = plant(kit, "long.test.ts")
    assert lines(flat.source) > 3 * HARD["nloc"] and "if (" not in flat.source
    assert {p.rule for p in kit if p.file == "long.test.ts"} == {"max-lines-per-function", "max-statements"}
    assert lines(plant(kit, "long.test.tsx").source) > HARD["component_lines"]
    assert not any(p.red for p in kit if ".test.ts" in p.file and p.file != "branchy.test.ts")
    assert plant(kit, "branchy.test.ts").red
    assert {"react/jsx-max-depth", "react/no-multi-comp", "@typescript-eslint/max-params"} <= {p.rule for p in kit}
    own = planted.plants("own")
    assert {p.file.rsplit(".", 1)[1] for p in own} == {"js", "css"}
    assert "max-params" in {p.rule for p in own} and "react/jsx-max-depth" not in {p.rule for p in own}


def test_cognitive_complexity_is_planted_at_exactly_one_over_its_limit():
    source = plant(planted.plants("own"), "cognitive.js").source
    # the loop counts 1, an if inside it 2 (one for its nesting), an if outside it 1
    inside = source.split("for (", 1)[1].split("\n  }\n", 1)[0].count("if (")
    outside = source.count("if (") - inside
    assert 1 + 2 * inside + outside == HARD["cognitive"] + 1
    assert source.count("if (") + 2 <= HARD["ccn"]  # not red for its branches


def test_the_planted_css_is_one_over_each_stylelint_limit():
    css = planted.plants("own")
    assert plant(css, "nesting.css").source.count("{") == HARD["css_nesting"] + 2  # the root rule and 4 below it
    compound = plant(css, "compound.css").source.split("{")[0].split()
    assert compound == [f".c{i}" for i in range(HARD["css_compound"] + 1)]
    assert plant(css, "specific.css").source.split("{")[0].count(".") == HARD["css_specificity"] + 1
    assert plant(css, "id.css").source.startswith("#")
    assert {p.rule for p in css if p.file.endswith(".css") and p.red} == {
        "max-nesting-depth",
        "selector-max-compound-selectors",
        "selector-max-id",
        "selector-max-specificity",
    }
    assert not plant(css, "fits.css").red


def found_as_planted(kind: str) -> dict[str, list[str]]:
    """What the real tools find when the configuration holds: each red plant's rule, nothing for a green one."""
    found: dict[str, list[str]] = {}
    for p in planted.plants(kind):
        found.setdefault(p.file, [])
        if p.red:
            found[p.file].append(p.rule)
    return found


def test_the_kit_is_installed_and_every_plant_found_as_planted_is_green(tmp_path, capsys):
    npm = Npm(found=found_as_planted("frontend"))
    env = {"CRISSP_CACHE": str(tmp_path / "cache")}
    assert planted.main(["frontend"], env, run=npm, which=lambda name: f"/usr/bin/{name}") == 0
    assert [c[0] for c in npm.calls] == ["npm", "eslint", "stylelint"]
    where = frontend_lint.place(env)
    assert npm.calls[1][1][:2] == ["--config", str(where / "eslint.config.mjs")]
    assert npm.envs[1]["CRISSP_REACT_COMPILER"] == "0"
    out = capsys.readouterr().out
    assert f"ok: the frontend-lint kit holds the limits, {len(planted.plants('frontend'))} planted pieces" in out


def test_crissps_own_configuration_is_linted_with_its_own_tools(capsys):
    npm = Npm(found=found_as_planted("own"))
    assert planted.main(["own"], {}, run=npm) == 0
    assert [(c[0], c[1][1]) for c in npm.calls] == [
        ("eslint", str(OWN / "eslint.config.js")),
        ("stylelint", str(OWN / "stylelint.config.mjs")),
    ]
    assert "ok: crissp's own lint holds the limits" in capsys.readouterr().out


def test_a_rule_that_misses_a_plant_or_finds_a_green_one_is_red(capsys):
    found = found_as_planted("own")
    found["branchy.js"] = []
    found["long.test.js"] = ["max-lines-per-function"]
    assert planted.main(["own"], {}, run=Npm(found=found)) == 1
    out = capsys.readouterr().out
    assert "FAILED: branchy.js: complexity must find it, and did not" in out
    assert "FAILED: long.test.js: max-lines-per-function must not find it, and did" in out


def test_a_plant_that_does_not_parse_is_red(capsys):
    found = found_as_planted("own")
    found["nested.js"].append("parse-error")
    assert planted.main(["own"], {}, run=Npm(found=found)) == 1
    assert "FAILED: nested.js does not parse" in capsys.readouterr().out


def test_a_tool_that_cannot_run_is_red(capsys):
    assert planted.main(["own"], {}, run=Npm(fail={"eslint"}, found=found_as_planted("own"))) == 1
    assert "FAILED: eslint could not run" in capsys.readouterr().out


def test_without_npm_or_with_a_failed_install_the_kit_is_red(tmp_path, capsys):
    env = {"CRISSP_CACHE": str(tmp_path / "cache")}
    assert planted.main(["frontend"], env, run=Npm(), which=lambda name: None) == 1
    assert "npm is missing" in capsys.readouterr().out
    assert planted.main(["frontend"], env, run=Npm(fail={"npm"}), which=lambda name: f"/usr/bin/{name}") == 1


def test_it_says_how_to_use_it(capsys):
    assert planted.main([], {}) == 2
    assert planted.main(["nonsense"], {}) == 2
    assert "usage" in capsys.readouterr().out
