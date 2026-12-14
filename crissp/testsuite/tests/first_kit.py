"""The fixtures E11-F11-02's tests share: a small Python and TypeScript project in a real git repository, and stand-in
runners that are the project's own (a .venv/bin/python, a node_modules/.bin/vitest) and write down how they were run."""

import json
import os
import subprocess
import sys
from pathlib import Path

from gitrepo import git

ORDERS = "def total(a):\n    return a + 1\n"
TEST_ORDERS = "from shop.orders import total\n\n\ndef test_total():\n    assert total(1) == 2\n"
FEE = "\n\ndef fee():\n    return 5\n"
TEST_FEE = "from shop.orders import fee\n\n\ndef test_fee():\n    assert fee() == 5\n"
IGNORED = ".venv/\nnode_modules/\n__pycache__/\n"


def write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def files(root: Path, made: dict[str, str]) -> None:
    for rel, content in made.items():
        write(root / rel, content)


def commit(root: Path) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "x")
    return git(root, "rev-parse", "HEAD").strip()


def suites(venvs: list[str], steps: list[dict] | None = None) -> str:
    return json.dumps({"audit": {"quality": {"paths": ["app"]}}, "setup": {"venvs": venvs}, "steps": steps or []})


def shop(root: Path, venvs: tuple[str, ...] = ("app/backend",)) -> str:
    """A Python project (app/backend: shop.orders and its test) in a new repository; its first commit."""
    root.mkdir(parents=True, exist_ok=True)
    git(root, "init", "-q")
    files(
        root,
        {
            ".gitignore": IGNORED,
            "crissp/testsuite/suites.json": suites(list(venvs)),
            "app/backend/pyproject.toml": "",
            "app/backend/shop/__init__.py": "",
            "app/backend/shop/orders.py": ORDERS,
            "app/backend/tests/test_orders.py": TEST_ORDERS,
        },
    )
    return commit(root)


def script(path: Path, body: str) -> Path:
    write(path, "#!/bin/sh\n" + body)
    path.chmod(0o755)
    return path


def venv(folder: Path, log: Path, exit_code: int | None = None) -> Path:
    """folder/.venv/bin/python: writes down where and how it ran, then is this Python (or exits with exit_code)."""
    then = f"exit {exit_code}\n" if exit_code is not None else f'exec "{sys.executable}" "$@"\n'
    return script(folder / ".venv/bin/python", f'printf \'%s|%s\\n\' "$PWD" "$*" >> "{log}"\n{then}')


def calls(log: Path) -> list[tuple[str, str]]:
    """(where, its arguments) of each run a stand-in wrote down."""
    lines = log.read_text().splitlines() if log.is_file() else []
    return [tuple(line.split("|", 1)) for line in lines]


def state(root: Path) -> tuple[str, str]:
    """What the repository says of itself: its worktrees and its status, read without git's environment."""
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def said(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, env=clean, capture_output=True, text=True, check=True).stdout

    return said("worktree", "list", "--porcelain"), said("status", "--porcelain")


def refusal(line: str, where: str) -> bool:
    """A line in the refusal format, `AI-SDLC-014: <where>: <what is wrong>. <what to do>.`, for where."""
    head = f"AI-SDLC-014: {where}"
    rest = line.removeprefix(head)
    return line.startswith(head) and ": " in rest and ". " in rest and line.endswith(".")
