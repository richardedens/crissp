"""The parts of the Complexity page (E11-F5-01) and their ratings, the way SonarQube rates maintainability: by the share
of a part's code lines that sit in functions over crissp's limits, A at most 5%, B at most 10%, C at most 20%, D at
most 50%, E above. The parts are the backend and the frontend (suites.json architecture) and every folder; a file
outside both is other. Pure: what the quality step measured in, the ratings out.
"""

import math
from collections import Counter
from pathlib import PurePosixPath

RATINGS = ((5, "A"), (10, "B"), (20, "C"), (50, "D"), (math.inf, "E"))
LANGUAGES = {
    **dict.fromkeys((".py",), "Python"),
    **dict.fromkeys((".js", ".jsx", ".mjs", ".cjs"), "JavaScript"),
    **dict.fromkeys((".ts", ".tsx"), "TypeScript"),
    **dict.fromkeys((".vue",), "Vue"),
    **dict.fromkeys((".svelte",), "Svelte"),
    **dict.fromkeys((".go",), "Go"),
    **dict.fromkeys((".java", ".kt", ".scala"), "JVM"),
    **dict.fromkeys((".cs",), "C#"),
}
SIDES = ("backend", "frontend")


def language(file: str) -> str:
    return LANGUAGES.get(PurePosixPath(file).suffix, "Other")


def _inside(file: str, folder: str) -> bool:
    return file == folder or file.startswith(folder.rstrip("/") + "/")


def part(file: str, arch: dict) -> str:
    """backend or frontend, by the folders suites.json architecture names; other for the rest."""
    return next((side for side in SIDES if any(_inside(file, f) for f in arch.get(side, []))), "other")


def folder(file: str) -> str:
    return str(PurePosixPath(file).parent)


def rating(share: float) -> str:
    return next(grade for top, grade in RATINGS if share <= top)


def _rated(name: str, kind: str, files: list[dict], over: Counter) -> dict:
    lines = sum(f["lines"] for f in files)
    bad = sum(over[f["file"]] for f in files)
    share = round(100 * bad / lines, 1) if lines else 0.0
    found = {"name": name, "kind": kind, "files": len(files), "lines": lines, "over": bad, "share": share}
    return {**found, "rating": rating(share)}


def ratings(sizes: list[dict], candidates: list[dict], arch: dict) -> list[dict]:
    """The backend and the frontend (when they hold code), then every folder by name."""
    over = Counter()
    for c in candidates:
        over[c["file"]] += c["nloc"]
    sides = [(side, [f for f in sizes if part(f["file"], arch) == side]) for side in SIDES]
    found = [_rated(side, "part", files, over) for side, files in sides if files]
    folders = sorted({folder(f["file"]) for f in sizes})
    return found + [_rated(d, "folder", [f for f in sizes if folder(f["file"]) == d], over) for d in folders]
