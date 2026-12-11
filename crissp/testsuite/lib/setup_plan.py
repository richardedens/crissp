"""What a run needs installed, and installing only what is missing or out of date (crissp/testsuite/setup.sh runs it).

Safe to run before every run: when everything is in place it costs a few file reads and prints nothing. It prints what
it changed; when something cannot be installed it says how to fix it and exits non-zero. What a project needs is in its
crissp/testsuite/suites.json (setup, lib/project.py):

- uv               runs the pinned test tools (crissp/testsuite/requirements.txt); never installed from here: the
                   command is printed
- Python 3.12+     the interpreter that runs this
- the venvs' Python
                   suites.json `python` (like 3.15), found by uv (uv python find; uv python install when it is not on
                   this machine), never crissp's own (uvx: 3.12) (F-206); without it CRISSP_PYTHON, default this one
- setup.venvs      a part's own Python environment, <dir>/.venv from <dir>/requirements-dev.txt. A venv is
                     missing  no .venv/bin/python
                     broken   its python points at an interpreter that is gone (Python was upgraded or removed)
                     moved    its scripts start with another folder's path (the repository was moved or copied)
                     other-python
                              suites.json names another Python than the one that made it (its pyvenv.cfg)
                     stale    its requirements changed since it was installed (a stamp in .venv holds a hash of every
                              requirements file it was installed from, following -r)
                   a missing, broken, moved or other-python venv is made anew; a stale one gets pip install -r again
- setup.npm        a part's node_modules: missing, or stale when package-lock.json is newer than npm's own record of
                   what it installed (node_modules/.package-lock.json): then npm ci
- setup.needs      commands the steps need ({command, hint}): never installed from here; the hint says how

    python3 crissp/testsuite/lib/setup_plan.py plan     one line per thing to do ("venv <dir> <state>", "npm <dir> <state>",
                                                        "need <command> <hint>", "python too-old <version>", "uv missing")
    python3 crissp/testsuite/lib/setup_plan.py apply    do it (setup.sh)
"""

import hashlib
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

ENGINE = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE))
import project  # noqa: E402

STAMP = ".testsuite-installed"
MIN_PYTHON = (3, 12)
BREW_UV = Path("/opt/homebrew/bin/uv")


def requirement_files(path: Path, seen: set[Path] | None = None) -> list[Path]:
    """This requirements file and every file it includes with -r (relative to the file that names it)."""
    seen = set() if seen is None else seen
    path = path.resolve()
    if path in seen or not path.is_file():
        return []
    seen.add(path)
    out = [path]
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith(("-r ", "--requirement ")):
            out += requirement_files(path.parent / line.split(None, 1)[1].strip(), seen)
    return out


def fingerprint(app: Path, root: Path) -> str:
    digest = hashlib.sha256()
    for f in requirement_files(app / "requirements-dev.txt"):
        digest.update(
            str(f.relative_to(root) if f.is_relative_to(root) else f).encode() + b"\0" + f.read_bytes() + b"\0"
        )
    return digest.hexdigest()


def venv_minor(venv: Path) -> str | None:
    """The Python that made the venv, like 3.15 (pyvenv.cfg: venv writes version, uv writes version_info)."""
    try:
        lines = (venv / "pyvenv.cfg").read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip() in ("version", "version_info"):
            return ".".join(value.strip().split(".")[:2])
    return None


def venv_state(app: Path, root: Path, want: str | None = None) -> str:
    venv = app / ".venv"
    python = venv / "bin" / "python"
    if not python.is_symlink() and not python.exists():
        return "missing"
    if not python.exists():  # a symlink to an interpreter that is gone
        return "broken"
    for script in ("pip", "pytest", "ruff"):
        path = venv / "bin" / script
        if path.is_file():
            first = path.read_bytes().split(b"\n", 1)[0].decode(errors="replace")
            if first.startswith("#!") and not first[2:].strip().startswith(str(venv)):
                return "moved"
    if want and venv_minor(venv) != want:
        return "other-python"
    stamp = venv / STAMP
    if not stamp.is_file() or stamp.read_text().strip() != fingerprint(app, root):
        return "stale"
    return "ok"


def npm_state(frontend: Path) -> str:
    record = frontend / "node_modules" / ".package-lock.json"
    if not record.is_file():
        return "missing"
    if (frontend / "package-lock.json").stat().st_mtime > record.stat().st_mtime:
        return "stale"
    return "ok"


def uv_path(which=shutil.which, brew: Path = BREW_UV) -> str | None:
    return which("uv") or (str(brew) if brew.is_file() else None)


def project_python(want: str, uv: str, run=subprocess.run) -> str | None:
    """The interpreter of Python <want> uv finds (never a venv's), installed by uv when it finds none; None when not."""

    def find() -> str | None:
        done = run([uv, "python", "find", "--system", want], capture_output=True, text=True, check=False)
        return done.stdout.strip() or None if done.returncode == 0 else None

    found = find()
    if (
        found is None
        and run([uv, "python", "install", want], capture_output=True, text=True, check=False).returncode == 0
    ):
        found = find()
    return found


def plan(
    root: Path, conf: dict, version: tuple = tuple(sys.version_info[:2]), *, which=shutil.which, brew: Path = BREW_UV
) -> list[str]:
    """What to do, one line each; empty: everything is in place."""
    out = []
    if version < MIN_PYTHON:
        out.append(f"python too-old {'.'.join(map(str, version))}")
    if uv_path(which, brew) is None:
        out.append("uv missing")
    for app in conf["setup"]["venvs"]:
        state = venv_state(root / app, root, conf.get("python"))
        if state != "ok":
            out.append(f"venv {app} {state}")
    for app in conf["setup"]["npm"]:
        state = npm_state(root / app)
        if state != "ok":
            out.append(f"npm {app} {state}")
    for need in conf["setup"]["needs"]:
        if which(need["command"]) is None:
            out.append(f"need {need['command']} {need['hint']}")
    return out


def stamp(app: Path, root: Path) -> None:
    (app / ".venv" / STAMP).write_text(fingerprint(app, root) + "\n")


def said(state: str, want: str | None) -> str:
    """What setup did to a venv, in its own line."""
    if state == "stale":
        return "updated (its requirements changed)"
    return f"made anew ({state})" + (f" with Python {want}" if want else "")


@dataclass(frozen=True)
class Machine:
    """What apply touches on this machine; tests hand in stand-ins. python: the interpreter that makes a venv when the
    project names no Python (default CRISSP_PYTHON, else this one); out and err default to sys.stdout and stderr."""

    runner: Callable = subprocess.run
    which: Callable = shutil.which
    brew: Path = BREW_UV
    version: tuple = tuple(sys.version_info[:2])
    python: str | None = None
    find: Callable = project_python
    out: TextIO | None = None
    err: TextIO | None = None


@dataclass(frozen=True)
class Install:
    """One apply: the project, its configuration, the machine, and the log every command writes to."""

    root: Path
    conf: dict
    machine: Machine
    log: Path

    def sh(self, argv: list[str], cwd: Path) -> bool:
        """Run one command with its output in the log; whether it succeeded."""
        with open(self.log, "a") as f:
            done = self.machine.runner(argv, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        return done.returncode == 0

    def say(self, line: str) -> None:
        print(f"setup: {line}", file=self.machine.out or sys.stdout)

    def fail(self, why: str) -> int:
        """Why setup stopped, with the last lines the commands wrote; the exit code."""
        err = self.machine.err or sys.stderr
        print(f"setup: {why}", file=err)
        tail = self.log.read_text().splitlines()[-15:]
        if tail:
            print("----- last lines of crissp/testsuite/results/setup.log -----", *tail, sep="\n", file=err)
        return 1

    def interpreter(self, want: str | None) -> str | None:
        """The Python a venv is made with: Python <want> as uv finds it (F-206), else the machine's."""
        if not want:
            return self.machine.python or os.environ.get("CRISSP_PYTHON") or sys.executable
        return self.machine.find(want, uv_path(self.machine.which, self.machine.brew))


def make_venv(install: Install, app: Path, state: str) -> str | None:
    """A venv made anew (with Python <want> when the project names one, F-206) or updated; why not, or None."""
    target = app.relative_to(install.root)
    want = install.conf.get("python")
    if state != "stale":
        python = install.interpreter(want)  # F-206: the product's Python, never the one crissp runs on
        if not python:
            return (
                f"Python {want} (suites.json python) is not on this machine and uv could not install it "
                f"(network? try: uv python install {want})"
            )
        shutil.rmtree(app / ".venv", ignore_errors=True)
        if not install.sh([python, "-m", "venv", str(app / ".venv")], app):
            return f"could not make {target}/.venv ({python} -m venv)"
    pip = [str(app / ".venv" / "bin" / "python"), "-m", "pip", "install", "-q", "--disable-pip-version-check"]
    if not install.sh([*pip, "-r", "requirements-dev.txt"], app):
        return (
            f"could not install {target}/requirements-dev.txt (network? try: cd {target} && "
            ".venv/bin/pip install -r requirements-dev.txt)"
        )
    stamp(app, install.root)
    return None


# what apply does per line of the plan (target and state as the line says them): why it stops, or None when done
def _python_too_old(install: Install, target: str, state: str) -> str:
    return (
        f"this is Python {state}; the testsuite needs {'.'.join(map(str, MIN_PYTHON))} or newer "
        "(set CRISSP_PYTHON, or run it with a newer python3)"
    )


def _uv_missing(install: Install, target: str, state: str) -> str:
    return "uv is missing. Install it: brew install uv   (or: curl -LsSf https://astral.sh/uv/install.sh | sh)"


def _command_missing(install: Install, target: str, state: str) -> str:
    return f"{target} is missing: {state}"


def _venv(install: Install, target: str, state: str) -> str | None:
    why = make_venv(install, install.root / target, state)
    if why is None:
        install.say(f"{target}/.venv {said(state, install.conf.get('python'))}")
    return why


def _npm(install: Install, target: str, state: str) -> str | None:
    if install.machine.which("npm") is None:
        return "npm is missing. Install Node.js: brew install node"
    if not install.sh(["npm", "ci", "--no-audit", "--no-fund", "--loglevel=error"], install.root / target):
        return f"npm ci failed in {target} (network? try: cd {target} && npm ci)"
    install.say(f"{target}/node_modules installed (npm ci: {state})")
    return None


DO = {"python": _python_too_old, "uv": _uv_missing, "need": _command_missing, "venv": _venv, "npm": _npm}


def apply(root: Path, conf: dict, machine: Machine | None = None) -> int:
    """Install what plan() says is missing; 0 when everything is in place now, 1 with how to fix it when not."""
    machine = machine or Machine()
    log = project.results(root) / "setup.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("")
    install = Install(root, conf, machine, log)
    for line in plan(root, conf, machine.version, which=machine.which, brew=machine.brew):
        what, target, state = ([*line.split(" ", 2), "", ""])[:3]
        why = DO[what](install, target, state)
        if why:
            return install.fail(why)
    return 0


def main(argv: list[str], root: Path | None = None) -> int:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd not in ("plan", "apply"):
        print(__doc__, file=sys.stderr)
        return 2
    root = root or project.root()
    try:
        conf = project.load(root)
    except project.ConfigError as e:
        print(f"setup: {e}", file=sys.stderr)
        return 1
    if cmd == "plan":
        for line in plan(root, conf):
            print(line)
        return 0
    return apply(root, conf)


if __name__ == "__main__":  # pragma: no cover — run by setup.sh; main() is tested
    sys.exit(main(sys.argv))
