"""crissp/testsuite/lib/ruff_limits.py (E11-F1-02): ruff selected no complexity rule, so a 143-branch function passed the
lint. Every Python lint, crissp's own and every product's, now adds C90, PLR, RET, PIE and ERA with lib/limits.py's
numbers as --config overrides: a project's ruff configuration may make one stricter, never looser (D-04), and only four
preview rules come along (D-07). The real pinned ruff (a test tool) judges the planted functions."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import limits
import ruff_limits

CRISSP = limits.parse(None)


def knot(branches: int) -> str:
    """A function whose cyclomatic complexity is branches + 1."""
    body = "".join(f"    if x == {n}:\n        y += {n}\n" for n in range(branches))
    return f'"""A planted knot."""\n\n\ndef knot(x):\n    y = 0\n{body}    return y\n'


def settings(argv: list[str]) -> dict[str, str]:
    pairs = [argv[i + 1].split(" = ") for i, a in enumerate(argv) if a == "--config"]
    return dict(pairs)


def test_the_rules_come_on_top_of_the_selection_with_four_preview_rules_only():
    argv = ruff_limits.args(CRISSP, {})
    assert argv[:2] == ["--extend-select", "C90,PLR0,PLR1,PLR5,RET,PIE,ERA,PLR1702,PLR0904,PLR0914,PLR0917"]
    said = settings(argv)
    assert said["lint.preview"] == "true" and said["lint.explicit-preview-rules"] == "true"


def test_every_threshold_is_crissps_hard_limit():
    said = settings(ruff_limits.args(CRISSP, {}))
    assert said == {
        "lint.preview": "true",
        "lint.explicit-preview-rules": "true",
        "lint.mccabe.max-complexity": "15",
        "lint.pylint.max-branches": "12",
        "lint.pylint.max-statements": "50",
        "lint.pylint.max-args": "6",
        "lint.pylint.max-positional-args": "4",
        "lint.pylint.max-returns": "6",
        "lint.pylint.max-nested-blocks": "4",
        "lint.pylint.max-public-methods": "20",
        "lint.pylint.max-locals": "15",
    }
    assert set(ruff_limits.SETTINGS) <= set(limits.CRISSP)  # every number from lib/limits.py


def test_a_looser_ruff_configuration_does_not_loosen_a_threshold_and_a_stricter_one_holds():
    table = {"lint": {"mccabe": {"max-complexity": 30}, "pylint": {"max-args": 3, "max-returns": True}}}
    said = settings(ruff_limits.args(CRISSP, table))
    assert said["lint.mccabe.max-complexity"] == "15" and said["lint.pylint.max-args"] == "3"
    assert said["lint.pylint.max-returns"] == "6"  # not a number: crissp's
    legacy = {"mccabe": {"max-complexity": 9}, "lint": "not a table", "pylint": {"max-locals": 0}}  # ruff's older form
    said = settings(ruff_limits.args(CRISSP, legacy))
    assert said["lint.mccabe.max-complexity"] == "9" and said["lint.pylint.max-locals"] == "15"


def test_a_stricter_suites_json_limit_holds():
    said = settings(ruff_limits.args(limits.parse({"limits": {"ccn": 12, "positional": 3}}), {}))
    assert said["lint.mccabe.max-complexity"] == "12" and said["lint.pylint.max-positional-args"] == "3"


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_the_configuration_is_the_one_ruff_finds_from_the_folder_up_to_the_project(tmp_path):
    backend = tmp_path / "app/backend"
    backend.mkdir(parents=True)
    write(tmp_path / "pyproject.toml", "[tool.ruff.lint.mccabe]\nmax-complexity = 11\n")
    assert ruff_limits.configuration(backend, tmp_path) == {"lint": {"mccabe": {"max-complexity": 11}}}
    write(backend / "pyproject.toml", "[project]\nname = 'x'\n")  # no [tool.ruff]: ruff looks further up
    assert ruff_limits.configuration(backend, tmp_path)["lint"]["mccabe"]["max-complexity"] == 11
    write(backend / "ruff.toml", "[lint.pylint]\nmax-args = 4\n")
    assert ruff_limits.configuration(backend, tmp_path) == {"lint": {"pylint": {"max-args": 4}}}
    write(backend / ".ruff.toml", "not toml [")  # ruff itself says what is wrong with it
    assert ruff_limits.configuration(backend, tmp_path) == {"lint": {"pylint": {"max-args": 4}}}
    assert ruff_limits.configuration(tmp_path / "elsewhere", tmp_path / "elsewhere") == {}
    assert ruff_limits.configuration(Path("/"), tmp_path) == {}  # outside the project: up to the top, none there


def project_at(tmp_path: Path, suites: dict | str) -> Path:
    text = suites if isinstance(suites, str) else json.dumps(suites)
    write(tmp_path / "crissp/testsuite/suites.json", text)
    return tmp_path


def test_the_limits_are_the_projects_and_crissps_when_its_suites_json_cannot_be_read(tmp_path):
    root = project_at(tmp_path, {"product": "Shop", "complexity": {"limits": {"ccn": 12}}})
    assert limits.hard(ruff_limits.project_limits(root), "ccn") == 12
    project_at(tmp_path, "not json")
    assert ruff_limits.project_limits(root) == CRISSP


def test_the_command_line_prints_one_argument_per_line_for_the_folder(tmp_path, capsys):
    root = project_at(tmp_path, {"product": "Shop", "complexity": {"limits": {"ccn": 13}}})
    backend = root / "app/backend"
    write(backend / "pyproject.toml", "[tool.ruff.lint.pylint]\nmax-branches = 9\n")
    assert ruff_limits.main([], {"CRISSP_ROOT": str(root)}, backend) == 0
    said = settings(capsys.readouterr().out.splitlines())
    assert said["lint.mccabe.max-complexity"] == "13" and said["lint.pylint.max-branches"] == "9"
    assert ruff_limits.main([str(backend)], {}, root) == 0  # the folder named, the project from where it runs
    assert settings(capsys.readouterr().out.splitlines())["lint.pylint.max-branches"] == "9"
    assert ruff_limits.main(["a", "b"], {}, root) == 2


def ruff(folder: Path, argv: list[str]) -> list[str]:
    """The pinned ruff (a test tool) over the folder, isolated from crissp's own pyproject; the rules it reports."""
    cmd = [sys.executable, "-m", "ruff", "check", "--no-cache", "--output-format", "json", *argv, "."]
    done = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, check=False)
    assert done.returncode in (0, 1), done.stderr
    return sorted({f["code"] for f in json.loads(done.stdout)})


@pytest.fixture
def backend(tmp_path) -> Path:
    write(tmp_path / "pyproject.toml", '[tool.ruff]\nline-length = 120\n[tool.ruff.lint]\nselect = ["F"]\n')
    return tmp_path


def test_a_planted_function_over_the_complexity_limit_is_red_and_one_within_is_not(backend):
    write(backend / "knot.py", knot(15))  # complexity 16
    assert "C901" in ruff(backend, ruff_limits.args(CRISSP, {}))
    write(backend / "knot.py", knot(14))  # complexity 15: within
    assert "C901" not in ruff(backend, ruff_limits.args(CRISSP, {}))
    assert ruff(backend, []) == []  # without the arguments the project's own selection let it through


def test_a_projects_max_complexity_of_30_does_not_loosen_it_and_suites_json_ccn_12_holds(backend):
    write(backend / "pyproject.toml", "[tool.ruff.lint.mccabe]\nmax-complexity = 30\n")
    write(backend / "knot.py", knot(15))
    table = ruff_limits.configuration(backend, backend)
    assert "C901" in ruff(backend, ruff_limits.args(CRISSP, table))
    write(backend / "knot.py", knot(12))  # complexity 13: within crissp's 15, over the project's 12
    assert "C901" not in ruff(backend, ruff_limits.args(CRISSP, table))
    assert "C901" in ruff(backend, ruff_limits.args(limits.parse({"limits": {"ccn": 12}}), table))


def test_the_preview_rules_judge_positional_arguments_and_nesting(backend):
    write(backend / "wide.py", '"""Wide."""\n\n\ndef wide(a, b, c, d, e):\n    return a + b + c + d + e\n')
    assert "PLR0917" in ruff(backend, ruff_limits.args(CRISSP, {}))
