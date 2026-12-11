"""F-186: the engine starts its own Python helpers with the Python crissp itself runs on (CRISSP_PYTHON), never with
whatever python3 or uv finds first on PATH: inside a git hook that can be an older Python, which cannot parse the
engine (it is written for crissp's own Python, `except A, B:` included)."""

import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
ENGINE = REPO / "crissp"
sys.path.insert(0, str(ENGINE / "testsuite" / "lib"))
import hook
import run

ALLOWED = "${CRISSP_PYTHON:-python3}"
BARE = re.compile(r"(?<![\w./-])python3?(?![\w.-])")


def scripts() -> list[Path]:
    """Every bash script of the engine, and the git hook that starts it (the template's and this checkout's)."""
    skip = {"template", "tests", "node_modules", "results"}
    found = [p for p in ENGINE.rglob("*.sh") if not skip & set(p.relative_to(ENGINE).parts)]
    return sorted([*found, ENGINE / "template" / "githooks" / "pre-commit", REPO / ".githooks" / "pre-commit"])


def code(text: str) -> list[str]:
    """The commands, a continued line joined: comments left out."""
    lines = text.replace("\\\n", " ").splitlines()
    return [line for line in lines if line.strip() and not line.lstrip().startswith("#")]


def offenders(lines: list[str]) -> list[str]:
    """Each line that starts a Python another way: a bare python3, or uv run without --python (uv then picks one)."""
    bad = []
    for line in lines:
        if "uv run" in line:  # uv runs `python` in an environment made from the Python --python names
            ok = f"--python {ALLOWED}" in line.replace('"', "") or '--python "$CRISSP_PYTHON"' in line
        else:
            ok = not BARE.search(line.replace(f'"{ALLOWED}"', "").replace('"$CRISSP_PYTHON"', ""))
        bad += [] if ok else [line.strip()]
    return bad


def test_every_engine_script_starts_python_as_crissp_runs():
    assert scripts(), "no engine scripts found"
    found = {str(p.relative_to(REPO)): offenders(code(p.read_text())) for p in scripts()}
    assert {k: v for k, v in found.items() if v} == {}


def test_the_steps_helpers_default_to_python3_only_when_crissp_did_not_say():
    helpers = (ENGINE / "testsuite" / "lib" / "steps.sh").read_text()
    assert 'CRISSP_PYTHON="${CRISSP_PYTHON:-python3}"' in helpers
    done = subprocess.run(
        ["bash", "-c", 'echo "$CRISSP_PYTHON"'],
        env={
            "PATH": "/usr/bin:/bin",
            "BASH_ENV": str(ENGINE / "testsuite" / "lib" / "steps.sh"),
            "CRISSP_PYTHON": "/x/py",
        },
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == "/x/py"


def test_this_projects_own_steps_start_python_as_crissp_runs():
    steps = json.loads((ENGINE / "testsuite" / "suites.json").read_text())["steps"]
    assert offenders([s["run"] for s in steps]) == []


def test_a_run_gives_every_step_the_python_it_runs_on(tmp_path, monkeypatch):
    monkeypatch.delenv("CRISSP_PYTHON", raising=False)
    step = {"key": "unit", "sources": [], "omit": [], "fail_under": None}
    assert run.env_for(step, tmp_path, tmp_path)["CRISSP_PYTHON"] == sys.executable
    monkeypatch.setenv("CRISSP_PYTHON", "/given/python")  # crissp's own command said which
    assert run.env_for(step, tmp_path, tmp_path)["CRISSP_PYTHON"] == "/given/python"


def test_the_hook_gives_every_lint_step_the_python_it_runs_on(tmp_path):
    seen = []

    def runner(cmd, cwd, check, env):
        seen.append(env)
        return subprocess.CompletedProcess(cmd, 0)

    step = {"key": "lint", "label": "Lint", "dir": ".", "run": "true"}
    assert hook._each(tmp_path, [step], None, {"PATH": "/usr/bin:/bin"}, runner=runner) == []
    assert seen[0]["CRISSP_PYTHON"] == sys.executable
    hook._each(tmp_path, [step], None, {"CRISSP_PYTHON": "/given/python"}, runner=runner)
    assert seen[1]["CRISSP_PYTHON"] == "/given/python"
