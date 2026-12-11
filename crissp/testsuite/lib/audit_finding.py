"""One finding of a scan (lib/audit.py), as every scanner's is said: what was scanned, the package or file, its id,
how bad it is, the fix, and whether it blocks a release. Standard library only."""

from typing import NamedTuple


class Finding(NamedTuple):
    """One finding: the scanner (source), what it scanned (target), the package or file and its version or place
    (installed), the advisory's or rule's id, the severity, the fix, the title, whether it blocks, and the advisory's
    other ids (aliases)."""

    source: str
    target: str
    package: str
    installed: str
    id: str
    severity: str
    fixed: str
    title: str
    blocks: bool
    aliases: tuple | list = ()

    def said(self) -> dict:
        """The finding as a scan's report holds it (results/<scan>.json)."""
        return {
            "source": self.source,
            "target": self.target,
            "package": self.package,
            "installed": self.installed,
            "id": self.id,
            "aliases": list(self.aliases),
            "severity": self.severity,
            "fixed": self.fixed,
            "title": self.title,
            "blocks": self.blocks,
        }


class Found:
    """What a scan found so far: what it scanned, its problems, its findings, and the places it names that are not
    there (absent)."""

    def __init__(self) -> None:
        self.scanned: list[str] = []
        self.problems: list[str] = []
        self.findings: list[dict] = []
        self.absent: list[str] = []
