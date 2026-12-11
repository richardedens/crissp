"""lib/run.py runs the product's steps (crissp/testsuite/run.sh is its door): each in its folder, with what it needs to
know, its output in its log, the run's result in steps.json; the gate for the gated steps that ran. Real bash commands
on a small example product; pytest itself is never started from here."""

import importlib.util
import json
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
spec = importlib.util.spec_from_file_location("run_under_test", LIB / "run.py")
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

CONF = {
    "product": "Shop",
    "steps": [
        {
            "key": "unit",
            "label": "Unit tests",
            "dir": "app",
            "seconds": 3,
            "gate": True,
            "sources": ["app/shop"],
            "omit": ["*/tests/*"],
            "fail_under": 100,
            "run": 'echo "in $(basename "$PWD") for $STEP"; echo "$COVERAGE_SOURCES|$COVERAGE_OMIT|$COVERAGE_FAIL_UNDER"; '
            'echo "$JUNIT $COVERAGE_JSON"; type covered | head -1; [ -z "${UNIT_FAILS:-}" ]',
        },
        {"key": "lint", "label": "Lint", "run": 'echo "lint: ${COVERAGE_SOURCES:-none}"'},
        {"key": "build", "label": "Build", "run": "echo built", "full_only": True},
        {"key": "elsewhere", "label": "In a folder that is gone", "dir": "gone", "run": "true", "full_only": True},
    ],
}


@pytest.fixture
def shop(tmp_path, monkeypatch):
    root = tmp_path / "shop"
    (root / "crissp" / "testsuite").mkdir(parents=True)
    (root / "crissp" / "testsuite" / "suites.json").write_text(json.dumps(CONF))
    (root / "app" / "shop").mkdir(parents=True)
    monkeypatch.delenv("UNIT_FAILS", raising=False)
    monkeypatch.setenv("COVERAGE_OMIT", "from-the-shell")  # never inherited by a step that leaves nothing out
    return root


def gate_stand_in(argv, **kw):
    """The gate is a Python script of the engine: here it only says what it was asked."""
    if argv[0] == sys.executable:
        kw["stdout"].write(" ".join(argv[1:]) + "\n")
        return subprocess.CompletedProcess(argv, 0)
    return subprocess.run(argv, **kw)  # noqa: PLW1510  (a stand-in: the caller's arguments, as given)


def results(root: Path) -> Path:
    return root / "crissp" / "testsuite" / "results"


def test_the_full_run_runs_every_step_in_its_folder_and_writes_what_it_proved(shop, capsys):
    assert run.main(["run.py"], shop, gate_stand_in) == 1  # the step in a folder that is gone is red
    out = capsys.readouterr().out
    assert "▸ Unit tests" in out and "passed (" in out and "▸ In a folder that is gone" in out and "failed (" in out
    r = results(shop)
    assert json.loads((r / "steps.json").read_text()) == {
        "unit": "passed",
        "gate": "passed",
        "lint": "passed",
        "build": "passed",
        "elsewhere": "failed",
    }
    rows = [json.loads(line) for line in (r / "steps.jsonl").read_text().splitlines()]
    assert [x["key"] for x in rows] == ["unit", "gate", "lint", "build", "elsewhere"] and rows[0][
        "label"
    ] == "Unit tests"
    unit = (r / "unit.log").read_text().splitlines()
    assert unit[0] == "in app for unit"
    assert unit[1] == f"{shop / 'app/shop'}|*/tests/*|100"  # what coverage measures, from the configuration
    assert unit[2] == f"{r / 'unit.xml'} {r / 'coverage-unit.json'}" and unit[3] == "covered is a function"
    assert (r / "lint.log").read_text() == "lint: none\n"  # no sources: no coverage settings, none from the shell
    assert (r / "gate.log").read_text().strip().endswith("gate.py --suites unit")
    assert (r / "elsewhere.log").read_text() == "no folder gone in the project\n"


def test_a_quick_run_leaves_out_the_full_run_only_steps_and_a_red_step_is_red(shop, monkeypatch, capsys):
    monkeypatch.setenv("UNIT_FAILS", "1")
    assert run.main(["run.py", "--quick"], shop, gate_stand_in) == 1
    assert json.loads((results(shop) / "steps.json").read_text()) == {
        "unit": "failed",
        "gate": "passed",
        "lint": "passed",
    }


def test_the_steps_a_change_touches_and_only_those(shop, capsys):
    (results(shop)).mkdir(parents=True)
    for name in ("lint.log", "unit.log", "gate.json", "coverage-unit.json"):
        (results(shop) / name).write_text("old")
    assert run.main(["run.py", "--quick", "lint"], shop, gate_stand_in) == 0
    r = results(shop)
    assert json.loads((r / "steps.json").read_text()) == {"lint": "passed"}
    assert (r / "unit.log").read_text() == "old" and (
        r / "gate.json"
    ).read_text() == "old"  # another step's results stay
    assert run.main(["run.py", "--quick", "unit", "gate", "build"], shop, gate_stand_in) == 0
    assert list(json.loads((r / "steps.json").read_text())) == ["unit", "gate", "build"]  # run order, not asked order
    assert not (r / "coverage-unit.json").exists() and not (r / "gate.json").exists()  # cleared before the step ran
    assert run.main(["run.py", "--quick", "gate"], shop, gate_stand_in) == 0
    assert (r / "gate.log").read_text().strip().endswith("gate.py")  # no gated step ran: the gate checks what it has


def test_a_step_the_product_does_not_have_or_a_broken_configuration_is_refused(shop, capsys):
    assert run.main(["run.py", "--quick", "smoke"], shop) == 2
    assert "run: unknown step smoke (known: unit gate lint build elsewhere)" in capsys.readouterr().err
    (shop / "crissp/testsuite/suites.json").write_text("{")
    assert run.main(["run.py"], shop) == 2 and "suites.json is not valid JSON" in capsys.readouterr().err
    assert run.select([], False, []) == []
    with pytest.raises(ValueError, match=r"\(known: none\)"):
        run.select([], False, ["x"])


def test_the_steps_of_a_run_are_chosen_in_run_order_and_the_gate_checks_what_ran():
    every = [
        {"key": "unit", "full_only": False, "suites": []},
        {"key": "e2e", "full_only": True, "suites": []},
        {"key": "gate", "full_only": False, "suites": ["unit", "e2e"]},
    ]
    assert [s["key"] for s in run.select(every, False, [])] == ["unit", "e2e", "gate"]
    quick = run.select(every, True, [])
    assert [s["key"] for s in quick] == ["unit", "gate"] and quick[-1]["suites"] == ["unit"]
    named = run.select(every, True, ["gate", "e2e"])  # a step named is run, also a full-only one in a quick run
    assert [s["key"] for s in named] == ["e2e", "gate"] and named[-1]["suites"] == ["e2e"]
    assert every[2]["suites"] == ["unit", "e2e"]  # the project's own steps are left as they are
    with pytest.raises(ValueError, match=r"unknown step a, b \(known: unit e2e gate\)"):
        run.select(every, False, ["a", "unit", "b"])


def test_covered_runs_pytest_under_coverage_with_the_step_s_settings(tmp_path):
    """lib/steps.sh: pytest under coverage, lines and branches, of the sources; JUnit and JSON where the gate reads them.
    Coverage is measured one way on one worker or many (an rcfile: parallel, patch = subprocess, then combine), so the
    gate sees the same numbers on a 2-CPU runner as on a 16-CPU laptop (E1-F1-02)."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "py").write_text('#!/usr/bin/env bash\necho "py $*" >> "$RESULTS/calls"\n[ "$*" != "${FAIL_ON:-}" ]\n')
    (bin_ / "py").chmod(0o755)
    env = {
        "PATH": "/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "PY": str(bin_ / "py"),
        "RESULTS": str(tmp_path),
        "CRISSP_ROOT": str(tmp_path),
        "STEP": "unit",
        "JUNIT": "J.xml",
        "COVERAGE_JSON": "C.json",
        "COVERAGE_SOURCES": "/s",
        "COVERAGE_OMIT": "*/t/*",
        "COVERAGE_FAIL_UNDER": "100",
    }
    rc = tmp_path / "coverage-unit.rc"
    assert subprocess.run(["bash", "-c", "covered tests -k x"], env=env, check=False).returncode == 0
    assert (tmp_path / "calls").read_text().splitlines() == [
        f"py -m coverage run --rcfile={rc} -m pytest -q -p no:cacheprovider --junitxml=J.xml tests -k x",
        f"py -m coverage combine --rcfile={rc} -q",
        f"py -m coverage json --rcfile={rc} -q -o C.json",
        f"py -m coverage report --rcfile={rc} --show-missing --fail-under=100",
    ]
    assert (
        rc.read_text()
        == (
            "[run]\nbranch = true\nparallel = true\npatch = subprocess\n"
            "disable_warnings = no-data-collected\nsource = /s\nomit = */t/*\n"
            "[report]\nexclude_lines =\n    ^\\s*if __name__ == .__main__.:\npartial_branches =\n    (?!)\n"  # F-176: no pragma
        )
    )
    below = {**env, "FAIL_ON": f"-m coverage report --rcfile={rc} --show-missing --fail-under=100"}
    assert (
        subprocess.run(["bash", "-c", "covered tests"], env=below, check=False).returncode == 1
    )  # under fail_under: red
    red = {**env, "FAIL_ON": f"-m coverage run --rcfile={rc} -m pytest -q -p no:cacheprovider --junitxml=J.xml"}
    assert subprocess.run(["bash", "-c", "covered"], env=red, check=False).returncode == 1  # a red test is red
    plain = {k: v for k, v in env.items() if not k.startswith("COVERAGE_") or k == "COVERAGE_JSON"}
    (tmp_path / "calls").unlink()
    assert subprocess.run(["bash", "-c", "covered"], env=plain, check=False).returncode == 0
    assert (
        rc.read_text()
        == "[run]\nbranch = true\nparallel = true\npatch = subprocess\ndisable_warnings = no-data-collected\n"
        "[report]\nexclude_lines =\n    ^\\s*if __name__ == .__main__.:\npartial_branches =\n    (?!)\n"
    )


def test_audit_runs_the_engines_security_scans_for_the_project(tmp_path):
    """A project's step names `audit run` (or secrets, sast): the engine's lib/audit.py, wherever crissp is installed."""
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text('{"audit": {"missing": "skip", "fs": ["app/backend"]}}')
    # F-106: the python running the tests first, as a terminal with crissp has it: a Mac's /usr/bin/python3 is 3.9
    env = {
        "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "CRISSP_ROOT": str(tmp_path),
    }
    done = subprocess.run(
        ["bash", "-c", "audit run"], capture_output=True, text=True, env=env, cwd=tmp_path, check=False
    )
    assert done.returncode == 0, done.stdout + done.stderr
    assert "not there yet, not scanned: app/backend" in done.stdout
    assert (tmp_path / "crissp/testsuite/results/audit.json").is_file()


def test_ruff_check_adds_the_bandit_rules_and_allows_asserts_and_made_up_passwords_in_tests(tmp_path):
    """F-44: a project's backend lint brings ruff's S rules on top of its own ruff configuration (never written into
    the project); a test may assert and use made-up secrets. E11-F1-02: crissp's limits for readable code come on top
    too, and ruff's JSON report goes to the hold (lib/ruff_hold.py), which judges it."""
    bin_ = stand_in_ruff(tmp_path)
    done = subprocess.run(
        ["bash", "-c", "ruff_check ."],
        capture_output=True,
        text=True,
        check=False,
        env={
            "PATH": "/usr/bin:/bin",
            "BASH_ENV": str(LIB / "steps.sh"),
            "PY": str(bin_ / "py"),
            "CRISSP_ROOT": str(tmp_path),
            "CRISSP_PYTHON": sys.executable,
            "ARGS_FILE": str(tmp_path / "args"),
        },
    )
    assert done.returncode == 0 and done.stdout == "ruff: clean\n", done.stdout + done.stderr
    argv = (tmp_path / "args").read_text().splitlines()
    assert argv[:6] == ["-m", "ruff", "check", "--no-cache", "--ignore-noqa", "--output-format"] and argv[-2] == "."
    assert argv[6:9] == ["json", "--extend-select", "E9,F63,F7,F82,S"]  # F-176: crissp's own rules on top, and a
    assert argv[9:11] == ["--extend-select", "C90,PLR0,PLR1,PLR5,RET,PIE,ERA,PLR1702,PLR0904,PLR0914,PLR0917"]
    assert "lint.mccabe.max-complexity = 10" in argv
    ignores = {argv[i + 1] for i, a in enumerate(argv) if a == "--extend-per-file-ignores"}
    assert {"**/tests/**:S101", "**/test_*.py:S105", "**/conftest.py:S106"} <= ignores
    assert not any(i.endswith(":S602") for i in ignores)  # a shell=True is never allowed, not even in a test


def stand_in_ruff(tmp_path: Path, *, catches: bool = True) -> Path:
    """py, standing in for the pinned ruff: it writes its arguments to $ARGS_FILE and reports a C901 on the last path
    it is given, the planted knot (E11-F3-02), unless it stands in for a ruff that misses it."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    hit = '[{"filename": "%s", "code": "C901", "location": {"row": 1, "column": 1}, "message": "m"}]'
    report = f"printf '{hit}' \"${{@: -1}}\"" if catches else "echo '[]'"
    (bin_ / "py").write_text(f'#!/usr/bin/env bash\nprintf \'%s\\n\' "$@" > "$ARGS_FILE"\n{report}\n')
    (bin_ / "py").chmod(0o755)
    return bin_


def test_ruff_check_proves_its_complexity_rule_on_a_planted_knot(tmp_path):
    """E11-F3-02: ruff lints a planted knot (complexity 20) beside the code, in a folder of its own that is gone
    afterwards; a ruff that misses it (the rule off, or looser than crissp's) makes the lint red."""
    bin_ = stand_in_ruff(tmp_path, catches=False)
    env = {
        "PATH": "/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "PY": str(bin_ / "py"),
        "CRISSP_ROOT": str(tmp_path),
        "CRISSP_PYTHON": sys.executable,
        "ARGS_FILE": str(tmp_path / "args"),
    }
    done = subprocess.run(["bash", "-c", "ruff_check"], capture_output=True, text=True, check=False, env=env)
    assert done.returncode == 1 and "ruff did not catch the planted knot" in done.stdout, done.stdout + done.stderr
    argv = (tmp_path / "args").read_text().splitlines()
    planted = Path(argv[-1])
    assert argv[-2] == "." and planted.name == "crissp_canary_knot.py" and not planted.parent.exists()


def knot(branches: int) -> str:
    body = "".join(f"    if x == {n}:\n        y += {n}\n" for n in range(branches))
    return f'"""A planted knot."""\n\n\ndef knot(x):\n    y = 0\n{body}    return y\n'


def test_ruff_check_is_red_on_a_new_knot_and_holds_the_knots_its_baseline_names(tmp_path):
    """E11-F1-02: the real pinned ruff (a test tool) on a planted function of complexity 16. A looser pyproject does
    not let it through; once the folder's baseline holds it (CRISSP_LINT_BASELINE, as crissp lint --baseline writes it),
    it passes, and a second knot is red."""
    backend = tmp_path / "app/backend"
    backend.mkdir(parents=True)
    (backend / "pyproject.toml").write_text("[tool.ruff.lint.mccabe]\nmax-complexity = 30\n")
    (backend / "knot.py").write_text(knot(15))
    env = {
        "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "PY": sys.executable,
        "CRISSP_ROOT": str(tmp_path),
        "CRISSP_PYTHON": sys.executable,
    }

    def lint(**more) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", "-c", "ruff_check ."], capture_output=True, text=True, check=False, env=env | more, cwd=backend
        )

    red = lint()
    assert red.returncode == 1 and "C901 `knot` is too complex (16 > 10)" in red.stdout, red.stdout + red.stderr
    assert lint(CRISSP_LINT_BASELINE="1").returncode == 0
    held = lint()
    assert held.returncode == 0 and "finding(s) held by crissp/testsuite/lint-baseline.json" in held.stdout
    (backend / "knot.py").write_text(knot(15) + "\n\n" + knot(15).split('"""\n', 2)[1].replace("knot", "other"))
    assert "C901 `other` is too complex" in lint().stdout


def test_without_py_it_runs_the_pinned_tools_with_uv(tmp_path):
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "uv").write_text('#!/usr/bin/env bash\necho "uv $*"\n')
    (bin_ / "uv").chmod(0o755)
    done = subprocess.run(
        ["bash", "-c", "py -m coverage --version"],
        capture_output=True,
        text=True,
        check=False,
        env={"PATH": f"{bin_}:/usr/bin:/bin", "BASH_ENV": str(LIB / "steps.sh"), "TOOLS": "/t/req.txt"},
    )
    assert (
        done.stdout
        == "uv run --quiet --no-project --python python3 --with-requirements /t/req.txt python -m coverage --version\n"
    )


def test_run_sh_is_a_door_to_run_py_after_setup():
    text = (LIB.parent / "run.sh").read_text()
    assert '"$SUITE/setup.sh" || exit 1' in text and 'exec "${CRISSP_PYTHON:-python3}" "$SUITE/lib/run.py" "$@"' in text
    assert 'export CRISSP_ROOT="${CRISSP_ROOT:-' in text


def test_run_as_a_script_it_runs_main(monkeypatch, tmp_path):
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))  # no configuration there: refused, with why
    monkeypatch.setattr(sys, "argv", ["run.py"])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(str(LIB / "run.py"), run_name="__main__")
    assert stopped.value.code == 2


MACHINE = {"cpus": 8, "cpu_from": "os.process_cpu_count", "memory_mb": 16384, "available_mb": 8192, "memory_from": "x"}


def test_a_parallel_step_gets_the_workers_this_machine_has_and_says_so(shop, capsys, monkeypatch):  # E1-F1-02
    monkeypatch.setattr(run.workers, "machine", lambda: MACHINE)
    monkeypatch.setenv("WORKERS", "99")  # never inherited from the shell
    monkeypatch.delenv("CRISSP_WORKERS", raising=False)
    conf = {
        "steps": [
            {
                "key": "unit",
                "label": "Unit tests",
                "dir": "app",
                "parallel": True,
                "tests": ["app/tests"],
                "run": 'echo "workers=$WORKERS ($WORKERS_WHY)"',
            },
            {"key": "lint", "label": "Lint", "run": 'echo "workers=${WORKERS:-none}"'},
        ]
    }
    (shop / "crissp/testsuite/suites.json").write_text(json.dumps(conf))
    for name in ("test_a.py", "test_b.py", "test_c.py"):
        (shop / "app" / "tests").mkdir(exist_ok=True)
        (shop / "app" / "tests" / name).write_text("")
    left = results(shop)
    left.mkdir(parents=True)
    for name in (".coverage-unit.host.123.456", "coverage-unit.rc"):  # what a stopped parallel run left behind
        (left / name).write_text("old")
    assert run.main(["run.py"], shop) == 0
    assert not (left / ".coverage-unit.host.123.456").exists() and not (left / "coverage-unit.rc").exists()
    out = capsys.readouterr().out
    assert ", 3 workers)" in out and out.count("workers)") == 1  # only the parallel step names its workers
    r = results(shop)
    assert (r / "unit.log").read_text() == "workers=3 (3 test files)\n" and (
        r / "lint.log"
    ).read_text() == "workers=none\n"
    rows = [json.loads(line) for line in (r / "steps.jsonl").read_text().splitlines()]
    assert rows[0]["workers"] == 3 and rows[0]["workers_why"] == "3 test files" and "workers" not in rows[1]
    monkeypatch.setenv("CRISSP_WORKERS", "1")
    assert run.main(["run.py"], shop) == 0 and ", 1 worker)" in capsys.readouterr().out


def test_covered_spreads_a_parallel_step_over_its_workers_and_combines_their_coverage(tmp_path):  # E1-F1-02
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "py").write_text('#!/usr/bin/env bash\necho "py $*" >> "$RESULTS/calls"\n')
    (bin_ / "py").chmod(0o755)
    env = {
        "PATH": "/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "PY": str(bin_ / "py"),
        "RESULTS": str(tmp_path),
        "CRISSP_ROOT": str(tmp_path),
        "STEP": "unit",
        "JUNIT": "J.xml",
        "COVERAGE_JSON": "C.json",
        "COVERAGE_SOURCES": "/s,/t",
        "COVERAGE_OMIT": "*/t/*",
        "WORKERS": "3",
    }
    assert subprocess.run(["bash", "-c", "covered tests"], env=env, check=False).returncode == 0
    rc = tmp_path / "coverage-unit.rc"
    assert (tmp_path / "calls").read_text().splitlines() == [
        f"py -m coverage run --rcfile={rc} -m pytest -q -p no:cacheprovider -n 3 --dist loadfile --junitxml=J.xml tests",
        f"py -m coverage combine --rcfile={rc} -q",
        f"py -m coverage json --rcfile={rc} -q -o C.json",
        f"py -m coverage report --rcfile={rc} --show-missing",
    ]
    assert (
        rc.read_text()
        == (
            "[run]\nbranch = true\nparallel = true\npatch = subprocess\n"
            "disable_warnings = no-data-collected\nsource = /s,/t\nomit = */t/*\n"
            "[report]\nexclude_lines =\n    ^\\s*if __name__ == .__main__.:\npartial_branches =\n    (?!)\n"  # F-176: no pragma
        )
    )
    (tmp_path / "calls").unlink()
    one = {**env, "WORKERS": "1"}  # one worker: no xdist, coverage measured the same way
    assert subprocess.run(["bash", "-c", "covered tests"], env=one, check=False).returncode == 0
    assert (tmp_path / "calls").read_text().splitlines()[
        0
    ] == f"py -m coverage run --rcfile={rc} -m pytest -q -p no:cacheprovider --junitxml=J.xml tests"


def test_the_pinned_tools_carry_pytest_xdist():
    assert any(line.startswith("pytest-xdist==") for line in run.TOOLS.read_text().splitlines())


def test_every_step_s_pytest_writes_its_timing_where_the_run_says(shop, monkeypatch):  # E1-F1-03
    monkeypatch.setenv("CRISSP_TIMING_DIR", "/from/the/shell")
    step = run.project.load(shop)["steps"][0]
    env = run.env_for(step, shop, results(shop))
    assert env["CRISSP_TIMING_DIR"] == str(results(shop) / "timing")
    assert env["CRISSP_PLUGINS"] == str(LIB / "pytest_plugin")
    timing = results(shop) / "timing"
    timing.mkdir(parents=True)
    for name in ("unit.jsonl", "unit.now.gw0.json", "lint.jsonl"):  # the last run's
        (timing / name).write_text("old")
    run.clear([step], results(shop))
    assert sorted(p.name for p in timing.iterdir()) == ["lint.jsonl"]  # only the steps of this run start afresh


def test_covered_loads_the_timing_plugin_when_the_run_names_it(tmp_path):  # E1-F1-03
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "py").write_text('#!/usr/bin/env bash\necho "py $* PYTHONPATH=$PYTHONPATH" >> "$RESULTS/calls"\n')
    (bin_ / "py").chmod(0o755)
    env = {
        "PATH": "/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "PY": str(bin_ / "py"),
        "RESULTS": str(tmp_path),
        "CRISSP_ROOT": str(tmp_path),
        "STEP": "unit",
        "JUNIT": "J.xml",
        "COVERAGE_JSON": "C.json",
        "CRISSP_PLUGINS": "/engine/plugins",
        "PYTHONPATH": "/theirs",
    }
    assert subprocess.run(["bash", "-c", "covered tests"], env=env, check=False).returncode == 0
    first = (tmp_path / "calls").read_text().splitlines()[0]
    assert "-m pytest -q -p no:cacheprovider -p crissp_timing --junitxml=J.xml tests" in first
    assert first.endswith("PYTHONPATH=/engine/plugins:/theirs")  # theirs kept, after the plugin's folder


def test_before_a_commit_ruff_check_lints_the_staged_python_only(tmp_path):
    """F-154: with the hook's staged list (CRISSP_STAGED) the backend lint checks the staged Python files of its folder,
    the project's excludes still holding (--force-exclude); with none staged there it says so and passes. E11-F1-02:
    some files only, so the hold leaves the baseline as it is."""
    bin_ = stand_in_ruff(tmp_path)
    (bin_ / "python3").symlink_to(sys.executable)  # F-186: crissp's Python first, as the hook has it (not a Mac's 3.9)
    backend = tmp_path / "app/backend"
    backend.mkdir(parents=True)
    baseline = tmp_path / "crissp/testsuite/lint-baseline.json"
    baseline.parent.mkdir(parents=True)
    baseline.write_text(json.dumps({"folders": {"app/backend": {"functions": {"old.py::f": {"C901": 1}}}}}))
    staged = tmp_path / "staged"
    staged.write_text("app/backend/api.py\napp/backend/my file.py\napp/backend/README.md\napp/frontend/a.js\n")
    env = {
        "PATH": f"{bin_}:/usr/bin:/bin",
        "BASH_ENV": str(LIB / "steps.sh"),
        "PY": str(bin_ / "py"),
        "CRISSP_STAGED": str(staged),
        "CRISSP_ROOT": str(tmp_path),
        "ARGS_FILE": str(tmp_path / "args"),
    }
    done = subprocess.run(
        ["bash", "-c", "ruff_check ."], capture_output=True, text=True, check=False, env=env, cwd=backend
    )
    argv = (tmp_path / "args").read_text().splitlines()
    assert argv[-4:-1] == ["--force-exclude", "api.py", "my file.py"] and "." not in argv, done.stderr
    assert done.returncode == 0 and "old.py::f" in baseline.read_text()  # not shrunk by a run of some files
    staged.write_text("app/frontend/a.js\n")
    done = subprocess.run(
        ["bash", "-c", "ruff_check ."], capture_output=True, text=True, check=False, env=env, cwd=backend
    )
    assert done.returncode == 0 and done.stdout == "ruff: no staged Python in this folder\n"
