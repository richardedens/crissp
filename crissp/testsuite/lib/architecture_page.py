"""The Architecture page's data (E11-F7-04): /dashboard/architecture.json (lib/serve.py), what
dashboard/architecture.html draws:

    product, monogram   the top bar
    map                 the architecture map of the HEAD commit (lib/arch_cache.py: built by lib/architecture.py when it
                        is not current, so the page draws without hand work); null when suites.json cannot be read
    complexity          {worst: {file: its worst cyclomatic complexity}, over: {file: [its functions over a limit]}}, as
                        the quality step wrote them (results/quality.json); empty before it ran
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_cache
import complexity_page
import project


def complexity(quality: dict) -> dict:
    over: dict[str, list[dict]] = {}
    for c in quality.get("candidates", []):
        over.setdefault(c["file"], []).append(c)
    return {"worst": {f["file"]: f["worst"] for f in quality.get("sizes", [])}, "over": over}


def state(root: Path) -> dict:
    settings = complexity_page.conf(root)
    quality = complexity_page.read_json(project.results(root) / "quality.json") or {}
    return {
        "product": settings["product"],
        "monogram": settings["monogram"],
        "map": arch_cache.load(root),
        "complexity": complexity(quality),
    }
