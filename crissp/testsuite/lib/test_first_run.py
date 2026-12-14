"""Test first (E11-F10-13), the runners: a test case run against the code as it was before, in the base's worktree.

    Runners           the callables that run tests (tests stand in for them):
                      pytest(cwd, nodeids) -> {nodeid: passed}   sys.executable -m pytest -v, one run per folder
                      collect(cwd, nodeids) -> {nodeid}          the same, --collect-only: the cases there were
                      vitest(cwd, file, pattern) -> passed       npx --no -- vitest run <file> -t <pattern>
                      jest(cwd, file, pattern) -> passed         npx --no -- jest <file> -t <pattern>
    belongs(id, nodeids)  a case id of one of the node ids (itself, or one of its parametrized cases)
    RunError          a run that could not be made (no pytest, a timeout, a usage error): said, never a pass
    pattern(name)     the -t pattern of a vitest or jest name: the name exactly, a %s or $x placeholder any text
    tool(package, test)   vitest, jest, e2e (Playwright, Cypress: not run here) or None, from the package.json and
                      what the test imports
    folder(tree, rel, markers)  the nearest folder above a file with one of the markers: where pytest runs (INI:
                      pyproject.toml, pytest.ini, tox.ini, setup.cfg), where vitest and jest run (package.json)

npx never installs (--no): the frontend's packages are the project's own node_modules, linked into the worktree.
Nothing is printed. Standard library only.
"""

import json
import os
import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

PYTEST_TIMEOUT = 600  # seconds for one folder's new pytest cases
FRONTEND_TIMEOUT = 300  # seconds for one vitest or jest case
OUTCOME = re.compile(r"^(\S.*::.*?) (PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\b")
INI = ("pyproject.toml", "pytest.ini", "tox.ini", "setup.cfg")
PLACEHOLDER = re.compile(r"%[sdifjoOp#%]|\\\$[A-Za-z_][\w.]*|\\\$\\\{[^}]*\\\}")
E2E = ("@playwright/test", "cypress")


class RunError(Exception):
    """A run that could not be made."""


def _run(argv: list[str], cwd: Path, timeout: int, env: dict | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=env, check=False)
    except subprocess.TimeoutExpired:
        raise RunError(f"{' '.join(argv[:4])} took over {timeout} s") from None
    except OSError as e:
        raise RunError(f"{argv[0]} could not start: {e}") from None


def _env(cwd: Path) -> dict:
    """The base's code first on the path, before an installed (editable) copy of the project."""
    paths = [str(cwd), *([str(cwd / "src")] if (cwd / "src").is_dir() else [])]
    return {**os.environ, "PYTHONPATH": os.pathsep.join([*paths, os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)}


def _pytest(cwd: Path, args: list[str]) -> subprocess.CompletedProcess:
    argv = [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--no-header", "--tb=no", *args]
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


def run_pytest(cwd: Path, nodeids: list[str]) -> dict[str, bool]:
    args = ["-v", "-o", "console_output_style=classic", "--continue-on-collection-errors", *_files(nodeids)]
    done = _pytest(cwd, args)
    found = (OUTCOME.match(line) for line in done.stdout.splitlines())
    return {m.group(1): m.group(2) in ("PASSED", "XPASS") for m in found if m and belongs(m.group(1), nodeids)}


def collect_pytest(cwd: Path, nodeids: list[str]) -> set[str]:
    done = _pytest(cwd, ["--collect-only", "-q", *_files(nodeids)])
    return {line.strip() for line in done.stdout.splitlines() if belongs(line.strip(), nodeids)}


def _npx(args: list[str], cwd: Path) -> bool:
    """A frontend runner through npx, never installing: did it pass?"""
    return _run(["npx", "--no", "--", *args], cwd, FRONTEND_TIMEOUT, {**os.environ, "CI": "1"}).returncode == 0


def run_vitest(cwd: Path, file: str, name: str) -> bool:
    return _npx(["vitest", "run", file, "-t", name], cwd)


def run_jest(cwd: Path, file: str, name: str) -> bool:
    return _npx(["jest", file, "-t", name], cwd)


@dataclass(frozen=True)
class Runners:
    pytest: Callable[[Path, list[str]], dict[str, bool]] = run_pytest
    collect: Callable[[Path, list[str]], set[str]] = collect_pytest
    vitest: Callable[[Path, str, str], bool] = run_vitest
    jest: Callable[[Path, str, str], bool] = run_jest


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


def folder(tree: Path, rel: str, markers: tuple[str, ...]) -> Path:
    """The nearest folder above a file in the tree that holds one of the markers; the tree itself for none."""
    here = (tree / rel).parent
    inside = (f for f in (here, *here.parents) if f.is_relative_to(tree))
    return next((f for f in inside if any((f / m).is_file() for m in markers)), tree)
