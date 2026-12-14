"""A refactor tool's TypeScript side (E11-F10-01): frontend-lint/refactor/<script>.mjs, run by Node.js with the
frontend-lint kit's pinned TypeScript, a JSON request on stdin and a JSON answer on stdout. The kit is installed into
crissp's cache the way the frontend lint installs it (lib/frontend_lint.py), and the script finds it by CRISSP_KIT.

    ask(root, script, request, tools)           the script's answer (a dict), run in the project's folder;
                                                ValueError when it refused the question ({"error": why}),
                                                LookupError when Node.js, the kit or the script is missing or broke
    kit(env, tools)                             the installed kit's folder, installed first when it is not
    quiet(argv, cwd)                            a command whose output goes to stderr, never stdout

Nothing here speaks on stdout: the crissp tool's MCP channel is there. Standard library only.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frontend_lint

SCRIPTS = frontend_lint.KIT / "refactor"
TIMEOUT = 60  # seconds: a tool call's budget is about a minute
NODE = "The refactor tools need Node.js 20 or newer (node and npm) for TypeScript: https://nodejs.org"


def quiet(argv: list[str], cwd: Path) -> int:
    """Run a command (npm ci); what it says goes to stderr, and only when it failed."""
    done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)
    if done.returncode:
        sys.stderr.write(done.stdout + done.stderr)
    return done.returncode


@dataclass(frozen=True)
class Tools:
    """Where node and npm are found, how the kit is installed (npm ci), how a script runs, and its environment
    (None: this process's); tests stand in for each."""

    which: Callable[[str], str | None] = shutil.which
    install: Callable[[list[str], Path], int] = quiet
    run: Callable[..., subprocess.CompletedProcess] = subprocess.run
    env: dict | None = None


REAL = Tools()


def kit(env: dict, tools: Tools = REAL) -> Path:
    npm = tools.which("npm")
    if npm is None:
        raise LookupError(NODE)
    where = frontend_lint.place(env)
    with contextlib.redirect_stdout(sys.stderr):
        installed = frontend_lint.install(where, tools.install, npm)
    if not installed:
        raise LookupError(f"crissp's frontend tools could not be installed in {where} (npm ci failed); try again.")
    return where


def _answer(script: str, done: subprocess.CompletedProcess) -> dict:
    if done.returncode != 0:
        said = " ".join(done.stderr.split())[-400:]
        raise LookupError(f"{script}.mjs failed: {said}")
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise LookupError(f"{script}.mjs answered no JSON")
    if "error" in answer:
        raise ValueError(str(answer["error"]))
    return answer


def ask(root: Path, script: str, request: dict, tools: Tools = REAL) -> dict:
    env = dict(os.environ if tools.env is None else tools.env)
    path = SCRIPTS / f"{script}.mjs"
    if not path.is_file():
        raise LookupError(f"this crissp has no {script}.mjs")
    node = tools.which("node")
    if node is None:
        raise LookupError(NODE)
    where = kit(env, tools)
    argv = [node, str(path)]
    try:
        done = tools.run(
            argv,
            cwd=root,
            input=json.dumps(request),
            capture_output=True,
            text=True,
            timeout=TIMEOUT,
            env=env | {"CRISSP_KIT": str(where)},
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise LookupError(f"{script}.mjs took over {TIMEOUT} s") from None
    return _answer(script, done)
