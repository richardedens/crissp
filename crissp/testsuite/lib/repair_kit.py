"""What every kind of repair shares (crissp repair, lib/repair.py): the Repair it proposes, the engine and template it
repairs from, the JSON it reads and writes, and which project it is in. Standard library only; it imports no repair
module, so each of them can import it.
"""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import guards  # F-173: the one Python

ENGINE = (
    Path(__file__).resolve().parents[2]
)  # the engine: crissp/ in the framework's checkout, crissp/engine/ installed
TEMPLATE = ENGINE / "template"
SUITES = Path("crissp/testsuite/suites.json")


@dataclass
class Repair:
    key: str
    what: str
    do: Callable[[], None]
    moves: list = field(default_factory=list)


def read(path: Path) -> dict | None:
    """A JSON object from the file; None when it is missing, broken or not an object (then it is not repaired)."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def is_engine(root: Path) -> bool:
    """The framework's own repository: its crissp/ is the engine, whose uxsuite holds code by design."""
    return (root / "crissp").resolve() == ENGINE.resolve()


def brought_in(root: Path) -> bool:
    """A project of its own with a crissp/ folder (the framework's repository keeps its engine there by design)."""
    return (root / "crissp").is_dir() and not is_engine(root)


def python_of(root: Path) -> str:
    """F-173: the project's Python for a template's {{PYTHON}}: its own, else the newest (guards.PYTHON)."""
    return guards.python(root) or guards.PYTHON
