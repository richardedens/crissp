"""Which PBI already takes a function (E11-F5-01): the open epics (crissp/backlog/E*.md) name the functions a PBI
rewrites as file::function (activity.py::session, crissp/testsuite/lib/gate.py::check); the first PBI whose text names
it takes it. A function is named by its path or by its file's name alone, as the backlog writes it. Read only.
"""

import re
from pathlib import Path, PurePosixPath

PBI = re.compile(r"^###\s+(E\d+-F\d+-\d+)\b")
REF = re.compile(r"([\w./-]+\.\w+)::([\w.()<>$-]+)")


def _pbi(line: str, current: str | None) -> str | None:
    """The PBI a line belongs to: a PBI's heading starts one, any other heading ends it."""
    heading = PBI.match(line)
    if heading:
        return heading.group(1)
    return None if line.startswith("#") else current


def refs(text: str) -> dict[str, str]:
    """file::function → the first PBI whose text names it."""
    found: dict[str, str] = {}
    pbi = None
    for line in text.splitlines():
        pbi = _pbi(line, pbi)
        for file, function in REF.findall(line) if pbi else []:
            found.setdefault(f"{file}::{function.rstrip('.')}", pbi)
    return found


def read(root: Path) -> dict[str, str]:
    found: dict[str, str] = {}
    for epic in sorted((root / "crissp" / "backlog").glob("E*.md")):
        found = {**refs(epic.read_text(errors="replace")), **found}
    return found


def pbi_of(file: str, function: str, found: dict[str, str]) -> str | None:
    return found.get(f"{file}::{function}") or found.get(f"{PurePosixPath(file).name}::{function}")
