"""Test first (E11-F10-13, E11-F11-02), the runners: a test case run by the project's own runner, in a worktree.

    runner_for(root, rel, setup, steps)   the Runner of a test file's folder (A-20): pytest on the step's PY (the
                      `PY=<path>` its run starts with, in a step whose dir holds the test), else on that folder's
                      setup.venvs .venv/bin/python; vitest or jest through node_modules/.bin in its package or a folder
                      above. Never sys.executable, uv run or npx (uv run would make a .venv, npx may install). Without
                      one: why not, a str (setup.venvs; npm ci in its folder)
    Runner            its kind (pytest, vitest, jest), its argv (argv[0] the project's own program) and its folder
                      (where it runs, from the project: the nearest INI or package.json)
    Runners           the callables that run tests (tests stand in for them):
                      pytest(cwd, runner, nodeids) -> {nodeid: passed}   <python> -m pytest -v, one run per folder
                      collect(cwd, runner, nodeids) -> {nodeid}          the same, --collect-only: the cases there were
                      vitest(cwd, runner, file, pattern) -> passed       node_modules/.bin/vitest run <file> -t <pattern>
                      jest(cwd, runner, file, pattern) -> passed         node_modules/.bin/jest <file> -t <pattern>
                      (both run_frontend: the Runner's argv tells them apart)
    belongs(id, nodeids)  a case id of one of the node ids (itself, or one of its parametrized cases)
    RunError          a run that could not be made (no pytest, a timeout, a usage error): said, never a pass
    pattern(name)     the -t pattern of a vitest or jest name: the name exactly, a %s or $x placeholder any text
    tool(package, test)   vitest, jest, e2e (Playwright, Cypress: not run here) or None, from the package.json and
                      what the test imports; kind(root, rel) the same for a file of the project
    folder(tree, rel, markers)  the nearest folder above a file with one of the markers: where pytest runs (INI:
                      pyproject.toml, pytest.ini, tox.ini, setup.cfg), where vitest and jest run (package.json)

Every run goes without git's own environment (lib/git_env.py): a test's git never reaches the repository being
committed. Nothing is printed. Standard library only.
"""

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from git_env import without_git

PYTEST_TIMEOUT = 600  # seconds for one folder's new pytest cases
FRONTEND_TIMEOUT = 300  # seconds for one vitest or jest case
OUTCOME = re.compile(r"^(\S.*::.*?) (PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b")
INI = ("pyproject.toml", "pytest.ini", "tox.ini", "setup.cfg")
PACKAGE = ("package.json",)
PLACEHOLDER = re.compile(r"%[sdifjoOp#%]|\\\$[A-Za-z_][\w.]*|\\\$\\\{[^}]*\\\}")
E2E = ("@playwright/test", "cypress")
STEP_PY = re.compile(r"^\s*PY=(\S+)")
BIN = "node_modules/.bin"
FIRST = {"vitest": ("run",), "jest": ()}  # the arguments a runner takes before the file


class RunError(Exception):
    """A run that could not be made."""


@dataclass(frozen=True)
class Runner:
    """How the tests of a folder run: pytest, vitest or jest; argv[0] the project's own program; the folder, from the
    project, they run in."""

    kind: str
    argv: tuple[str, ...]
    folder: str


def _read(path: Path) -> str:
    return path.read_text(errors="replace") if path.is_file() else ""


def folder(tree: Path, rel: str, markers: tuple[str, ...]) -> Path:
    """The nearest folder above a file in the tree that holds one of the markers; the tree itself for none."""
    here = (tree / rel).parent
    inside = (f for f in (here, *here.parents) if f.is_relative_to(tree))
    return next((f for f in inside if any((f / m).is_file() for m in markers)), tree)


def _holds(where: str, rel: str) -> bool:
    """Whether a folder of the project (a step's dir, a setup.venvs entry) holds the file."""
    where = where.strip("/")
    return where in ("", ".") or rel.startswith(where + "/")


def _step_python(root: Path, rel: str, steps: list[dict]) -> Path | None:
    """The PY the run of a step whose dir holds the test starts with, when it is there."""
    for step in (s for s in steps if _holds(s.get("dir", "."), rel)):
        found = STEP_PY.match(step.get("run", ""))
        python = root / step.get("dir", ".") / found.group(1) if found else None
        if python and python.is_file():
            return python
    return None


def _venv_python(root: Path, rel: str, setup: dict) -> Path | None:
    """The .venv/bin/python of the deepest setup.venvs folder that holds the test, when it is there."""
    held = sorted((f for f in setup.get("venvs", []) if _holds(f, rel)), key=len, reverse=True)
    found = (root / f.strip("/") / ".venv/bin/python" for f in held)
    return next((p for p in found if p.is_file()), None)


def _python(root: Path, rel: str, setup: dict, steps: list[dict]) -> Runner | str:
    python = _step_python(root, rel, steps) or _venv_python(root, rel, setup)
    where = folder(root, rel, INI).relative_to(root).as_posix()
    if python is None:
        return (
            f"no venv python for {where}: name its folder in setup.venvs (crissp/testsuite/suites.json; setup.sh makes "
            "its .venv), or start its step's run with PY=<its python>"
        )
    return Runner("pytest", (str(python), "-m", "pytest"), where)


def _program(root: Path, package: Path, kind: str) -> Path | None:
    """node_modules/.bin/<kind> in the package or the nearest folder above it in the project."""
    above = (f for f in (package, *package.parents) if f.is_relative_to(root))
    return next((f / BIN / kind for f in above if (f / BIN / kind).is_file()), None)


def _node(root: Path, rel: str) -> Runner | str:
    package = folder(root, rel, PACKAGE)
    where = package.relative_to(root).as_posix()
    kind = kind_of(root, rel)
    if kind not in FIRST:
        return f"no vitest or jest in {where}/package.json"
    program = _program(root, package, kind)
    if program is None:
        return f"no {BIN}/{kind} in {where} or a folder above: npm ci in {where}"
    return Runner(kind, (str(program), *FIRST[kind]), where)


def runner_for(root: Path, rel: str, setup: dict, steps: list[dict]) -> Runner | str:
    """The runner of a test file's folder (A-20), or why there is none."""
    root = Path(root)
    return _python(root, rel, setup, steps) if rel.endswith(".py") else _node(root, rel)


def _run(argv: list[str], cwd: Path, timeout: int, env: dict) -> subprocess.CompletedProcess:
    clean = without_git(env)  # F-228: never the hook's GIT_DIR or GIT_INDEX_FILE
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=clean, check=False)
    except subprocess.TimeoutExpired:
        raise RunError(f"{' '.join(argv[:4])} took over {timeout} s") from None
    except OSError as e:
        raise RunError(f"{argv[0]} could not start: {e}") from None


def _env(cwd: Path) -> dict:
    """The base's code first on the path, before an installed (editable) copy of the project."""
    paths = [str(cwd), *([str(cwd / "src")] if (cwd / "src").is_dir() else [])]
    return {**os.environ, "PYTHONPATH": os.pathsep.join([*paths, os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)}


def _pytest(cwd: Path, runner: Runner, args: list[str]) -> subprocess.CompletedProcess:
    argv = [*runner.argv, "-p", "no:cacheprovider", "--no-header", "--tb=no", *args]
    done = _run(argv, cwd, PYTEST_TIMEOUT, _env(cwd))
    if done.returncode in (3, 4) or "No module named pytest" in done.stderr:
        raise RunError(f"pytest could not run (exit {done.returncode}): {(done.stderr or done.stdout).strip()[-300:]}")
    return done


def _files(nodeids: list[str]) -> list[str]:
    """The files of the node ids: pytest runs the files, so a file that cannot be collected on the code before (an
    import of what is not there yet) is red, not a usage error."""
    return sorted({node.split("::")[0] for node in nodeids})


def belongs(found: str, nodeids: list[str]) -> bool:
    return any(found == node or found.startswith(node + "[") for node in nodeids)


def run_pytest(cwd: Path, runner: Runner, nodeids: list[str]) -> dict[str, bool]:
    args = ["-v", "-o", "console_output_style=classic", "--continue-on-collection-errors", *_files(nodeids)]
    done = _pytest(cwd, runner, args)
    found = (OUTCOME.match(line) for line in done.stdout.splitlines())
    return {m.group(1): m.group(2) in ("PASSED", "XPASS") for m in found if m and belongs(m.group(1), nodeids)}


def collect_pytest(cwd: Path, runner: Runner, nodeids: list[str]) -> set[str]:
    done = _pytest(cwd, runner, ["--collect-only", "-q", *_files(nodeids)])
    return {line.strip() for line in done.stdout.splitlines() if belongs(line.strip(), nodeids)}


def run_frontend(cwd: Path, runner: Runner, file: str, name: str) -> bool:
    """A vitest or jest case through the project's node_modules/.bin, never npx: did it pass?"""
    return _run([*runner.argv, file, "-t", name], cwd, FRONTEND_TIMEOUT, {**os.environ, "CI": "1"}).returncode == 0


@dataclass(frozen=True)
class Runners:
    pytest: Callable[[Path, Runner, list[str]], dict[str, bool]] = run_pytest
    collect: Callable[[Path, Runner, list[str]], set[str]] = collect_pytest
    vitest: Callable[[Path, Runner, str, str], bool] = run_frontend
    jest: Callable[[Path, Runner, str, str], bool] = run_frontend


REAL = Runners()


def pattern(name: str) -> str:
    return "^" + PLACEHOLDER.sub(".*", re.escape(name)) + "$"


def _dependencies(package: str) -> set[str]:
    try:
        data = json.loads(package)
    except ValueError:
        return set()
    held = [data.get(key) for key in ("dependencies", "devDependencies")] if isinstance(data, dict) else []
    return {name for deps in held if isinstance(deps, dict) for name in deps}


def tool(package: str, test: str) -> str | None:
    """Which runner a frontend test file is for, from its package.json and its imports."""
    if any(f'"{name}' in test or f"'{name}" in test for name in E2E):
        return "e2e"
    deps = _dependencies(package)
    found = [name for name in ("vitest", "jest") if name in deps or f'"{name}"' in test or f"'{name}'" in test]
    return found[0] if found else None


def kind_of(root: Path, rel: str) -> str | None:
    """tool() for a frontend test file of the project (or a worktree of it)."""
    return tool(_read(folder(root, rel, PACKAGE) / "package.json"), _read(root / rel))
