"""The Complexity page's data (E11-F5-01): /dashboard/complexity.json (lib/serve.py), what dashboard/complexity.html
shows, read from what the quality step wrote, never measured here:

    product, monogram   the top bar
    quality             false until the quality step has run with the Complexity page's measures (lib/quality_map.py)
    verdict             {ok, new, grown, problems}: new code within the limits (no new function over one), legacy not
                        grown (no function over a limit got worse, no clean part spoiled), and nothing unmeasured
    parts               the ratings per part: backend, frontend and every folder (lib/complexity_parts.py)
    distribution        the functions per band, and trend: the runs of the quality step (lib/quality_trend.py)
    candidates          every function over a limit with its scores, part, language, tests (from the architecture
                        map, lib/arch_cache.py), the PBI that already takes it (lib/backlog_refs.py) or the command that
                        plans its rewrite
    files               every file's code lines, worst score, part and language: the treemap
    clean               the clean paths (crissp/testsuite/clean-paths.json)
    held                the limits the candidates are held to
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_cache
import backlog_refs
import complexity_parts
import project
import quality_trend

PLAN = "crissp: plan a rewrite of {file}::{function}"


def read_json(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def conf(root: Path) -> dict:
    try:
        return project.load(root)
    except project.ConfigError:
        return {"product": root.name, "monogram": root.name[:1].upper(), "architecture": project.ARCHITECTURE}


def verdict(quality: dict) -> dict:
    """The quality gate: new code within the limits, legacy not grown, everything measured."""
    regressions = quality.get("regressions", [])
    new = [r for r in regressions if " is new and " in r]
    grown = [r for r in regressions if r not in new]
    problems = quality.get("problems", [])
    return {"ok": not (new or grown or problems), "new": new, "grown": grown, "problems": problems}


def tested(arch: dict | None) -> dict[str, dict]:
    """Per file on the architecture map: the tests that reach it, those of each function (from the coverage per test)
    and how many reach it through what imports it."""
    modules = [*arch["backend"]["modules"], *arch["frontend"]["modules"]] if arch else []
    return {
        m["id"]: {
            "tests": m["tests"],
            "reached": len(m["reached"]),
            "functions": {f["name"].rsplit(".", 1)[-1]: f["tests"] for f in m["functions"] if f.get("tests")},
        }
        for m in modules
    }


def _tests_of(c: dict, tests: dict) -> dict:
    module = tests.get(c["file"], {"tests": [], "reached": 0, "functions": {}})
    return {"tests": module["functions"].get(c["function"], module["tests"]), "reached": module["reached"]}


def candidate(c: dict, arch: dict, tests: dict, pbis: dict) -> dict:
    return {
        **c,
        **_tests_of(c, tests),
        "part": complexity_parts.part(c["file"], arch),
        "language": complexity_parts.language(c["file"]),
        "pbi": backlog_refs.pbi_of(c["file"], c["function"], pbis),
        "plan": PLAN.format(file=c["file"], function=c["function"]),
    }


def _file(f: dict, arch: dict) -> dict:
    return {**f, "part": complexity_parts.part(f["file"], arch), "language": complexity_parts.language(f["file"])}


def _measured(root: Path, quality: dict, arch: dict) -> dict:
    tests, pbis = tested(arch_cache.load(root)), backlog_refs.read(root)
    return {
        "quality": True,
        "verdict": verdict(quality),
        "parts": complexity_parts.ratings(quality["sizes"], quality["candidates"], arch),
        "distribution": quality["distribution"],
        "candidates": [candidate(c, arch, tests, pbis) for c in quality["candidates"]],
        "files": [_file(f, arch) for f in quality["sizes"]],
        "held": quality["held"],
        "date": quality.get("date", ""),
    }


def state(root: Path) -> dict:
    settings = conf(root)
    quality = read_json(project.results(root) / "quality.json") or {}
    clean = (read_json(root / "crissp" / "testsuite" / "clean-paths.json") or {}).get("clean", [])
    found = {
        "product": settings["product"],
        "monogram": settings["monogram"],
        "clean": clean,
        "trend": quality_trend.trend(root),
        "quality": False,
    }
    return {**found, **_measured(root, quality, settings["architecture"])} if "candidates" in quality else found
