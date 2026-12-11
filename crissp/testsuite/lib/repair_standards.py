"""E12-F1-05 (D-08): the engineering standard lands in every project. crissp init lays crissp/standards down;
`crissp repair --yes` puts a removed chapter back (a changed one is the engine repair's: crissp's own again).

Standard library only.
"""

import shutil
from pathlib import Path

from repair_kit import ENGINE, Repair, brought_in

STANDARDS = "crissp/standards"


def missing(root: Path) -> list[str]:
    """The standard's files (relative to crissp/standards) crissp has and the project lacks."""
    engine = ENGINE / "standards"
    shipped = sorted(p.relative_to(engine) for p in engine.rglob("*") if p.is_file())
    return [str(rel) for rel in shipped if not (root / STANDARDS / rel).is_file()]


def fix_standards(root: Path) -> Repair | None:
    if not brought_in(root):
        return None
    lacking = missing(root)
    if not lacking:
        return None

    def do() -> None:
        for rel in lacking:
            target = root / STANDARDS / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ENGINE / "standards" / rel, target)

    said = ", ".join(f"{STANDARDS}/{rel}" for rel in lacking)
    return Repair("standards", f"not there: {said} → this crissp's engineering standard", do)
