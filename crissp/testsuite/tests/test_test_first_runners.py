"""The runner of a test folder (lib/test_first_run.py runner_for, E11-F11-02): the step's PY, else that folder's
setup.venvs .venv/bin/python, else node_modules/.bin/<runner> in the package or a folder above; never sys.executable,
uv run or npx. Without one, why not: setup.venvs for pytest, npm ci in its folder for vitest and jest."""

import json
import os
import re
import sys
from pathlib import Path

import pytest
from first_kit import files, script

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import project
import test_first_run as run

STEPS = [
    {"key": "backend", "label": "Backend", "dir": "app/backend", "run": "PY=.venv-ci/bin/python covered"},
    {"key": "worker", "label": "Worker", "dir": "app/worker", "run": "PY=.venv-gone/bin/python covered"},
]
TOOLS = ("uv", "npx", sys.executable)


@pytest.fixture
def root(tmp_path):
    """Two Python parts with venvs of their own (the backend's step names its own PY too), one without, and three
    frontend packages: vitest with its node_modules, jest with node_modules a folder above, vitest without any."""
    suites = {"setup": {"venvs": ["app/backend", "app/worker"]}, "steps": STEPS}
    files(
        tmp_path,
        {
            "crissp/testsuite/suites.json": json.dumps(suites),
            "app/backend/tests/test_a.py": "def test_a():\n    pass\n",
            "app/worker/tests/test_b.py": "def test_b():\n    pass\n",
            "app/other/tests/test_c.py": "def test_c():\n    pass\n",
            "app/frontend/package.json": json.dumps({"devDependencies": {"vitest": "2"}}),
            "app/frontend/src/a.test.ts": 'it("a", () => {});\n',
            "app/web/package.json": json.dumps({"devDependencies": {"jest": "29"}}),
            "app/web/a.test.js": 'it("a", () => {});\n',
            "app/site/package.json": json.dumps({"devDependencies": {"vitest": "2"}}),
            "app/site/a.test.ts": 'it("a", () => {});\n',
        },
    )
    for rel in ("app/backend/.venv-ci", "app/backend/.venv", "app/worker/.venv"):
        script(tmp_path / rel / "bin/python", "exit 0\n")
    script(tmp_path / "app/frontend/node_modules/.bin/vitest", "exit 0\n")
    script(tmp_path / "node_modules/.bin/jest", "exit 0\n")
    return tmp_path


def runner(root: Path, rel: str):
    conf = project.load(root)
    return run.runner_for(root, rel, conf["setup"], conf["steps"])


def runs(found, kind: str, program: Path) -> None:
    assert not isinstance(found, str), found
    assert found.kind == kind
    assert os.path.realpath(found.argv[0]) == os.path.realpath(program)
    assert not any(tool in found.argv for tool in TOOLS), found.argv


def test_pytest_runs_on_the_steps_py_first_else_the_folders_setup_venv(root):
    """covers: E11-F11-02/AC-4 (the worker's step names a PY that is not there: its setup.venvs python)"""
    runs(runner(root, "app/backend/tests/test_a.py"), "pytest", root / "app/backend/.venv-ci/bin/python")
    runs(runner(root, "app/worker/tests/test_b.py"), "pytest", root / "app/worker/.venv/bin/python")


def test_without_a_venv_there_is_no_runner_and_setup_venvs_is_named(root):
    """covers: E11-F11-02/AC-4 (never sys.executable or uv run in its place)"""
    found = runner(root, "app/other/tests/test_c.py")
    assert isinstance(found, str) and "setup.venvs" in found, found


def test_vitest_and_jest_run_through_node_modules_bin_in_the_package_or_above(root):
    """covers: E11-F11-02/AC-5"""
    runs(runner(root, "app/frontend/src/a.test.ts"), "vitest", root / "app/frontend/node_modules/.bin/vitest")
    runs(runner(root, "app/web/a.test.js"), "jest", root / "node_modules/.bin/jest")


def test_without_node_modules_there_is_no_runner_npm_ci_in_its_folder(root):
    """covers: E11-F11-02/AC-5 (never npx in its place)"""
    found = runner(root, "app/site/a.test.ts")
    assert isinstance(found, str) and "npm ci in app/site" in found, found


REPO = Path(__file__).resolve().parents[3]


def _pythons(root: Path, conf: dict) -> None:
    """A python at every place crissp's own configuration names one: each setup.venvs .venv, each step's PY."""
    named = [f"{d.strip('/')}/.venv/bin/python" for d in conf["setup"]["venvs"]]
    named += [f"{s['dir']}/{m.group(1)}" for s in conf["steps"] if (m := re.match(r"\s*PY=(\S+)", s.get("run", "")))]
    for rel in named:
        script(root / rel, "exit 0\n")


def test_crissps_own_check_finds_a_runner_for_its_own_tests(tmp_path):
    """covers: E11-F11-02/AC-15 (crissp's real suites.json: a new test of the tools step is judged red first, never
    'could not be run' for want of a runner)"""
    conf = project.load(REPO)
    _pythons(tmp_path, conf)
    found = run.runner_for(tmp_path, "crissp/testsuite/tests/test_new.py", conf["setup"], conf["steps"])
    assert not isinstance(found, str), found
    assert found.kind == "pytest" and Path(found.argv[0]).is_relative_to(tmp_path), found
