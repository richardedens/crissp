"""The refactor tool covered (E11-F10-03): which tests reach a frontend file or function, before an agent changes it.

    covered(file, function?)   the answer, compact text for an agent's context
    tests_for(root, file, name)  the same tests as a list other refactor tools use:
                               [{"test": path from the project root, "kind": "import" | "journey" | "screen", "via": [...]}]

What is read, and how it is matched:
- import: the test files (*.test.*, *.spec.*, under __tests__/) that import the file, directly or through other modules
  (barrels, re-exports, the tsconfig's paths), file by file, with the chain between (frontend-lint/refactor/covered.mjs,
  the TypeScript compiler's module resolution). It also says the routes the code renders the file on and its screens.
- journey: a uxsuite walk (crissp/uxsuite/walks/*.json) that goes to one of those routes (":id", "[id]" and "*" stand
  for any one segment; a nested route's path, as written, matches the end of the path).
- screen: a screen test (tests/ui/*.json) whose screen (tests/ui/<item>-<screen>.json, or its "mockup") is one of the
  file's screens, or that names a path on one of its routes.
- coverage: the frontend's Istanbul report (coverage/coverage-final.json next to the nearest package.json above the
  file): how many of the function's (or the file's) statements ran, and the lines of those that did not.

Python files come with E11-F10-10. Standard library only; nothing is printed (stdout is the crissp tool's MCP channel).
"""

import json
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import refactor_node

FRONTEND = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
WALKS = Path("crissp/uxsuite/walks")
SCREEN_TESTS = Path("tests/ui")
REPORT = Path("coverage/coverage-final.json")
NONE = "none: pin it first (the pin tool)"
SHOWN = 10  # tests listed in an answer; the rest are counted
RANGES = 12  # line ranges listed of what did not run
SCREEN = re.compile(r"E\d+-F\d+-\d+-(.+)")

TOOLS = [
    {
        "name": "covered",
        "description": (
            "Call before changing a function, component or hook in a frontend file (.ts, .tsx, .js, .jsx, .mjs, "
            ".cjs): which tests hold it. Lists the test files that import it (directly or through barrels, re-exports "
            "and tsconfig paths, with the chain between), the uxsuite journeys and screen tests (tests/ui) of its "
            "route or screen, and, with the frontend's coverage report (coverage/coverage-final.json), which of its "
            "lines ran. None means pin it first (the pin tool), then change it."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "file": {
                    "type": "string",
                    "description": "The file, from the project's root: app/frontend/src/Orders.tsx",
                },
                "function": {"type": "string", "description": "A function, component or hook in it; omitted: the file"},
            },
            "required": ["file"],
            "additionalProperties": False,
        },
    }
]


@dataclass(frozen=True)
class Hit:
    """A test that reaches the code: its path, its kind, the import chain between and why it counts."""

    test: str
    kind: str
    via: tuple = ()
    why: str = ""

    def entry(self) -> dict:
        return {"test": self.test, "kind": self.kind, "via": list(self.via)}


def _file(root: Path, file) -> str:
    if not isinstance(file, str) or not file:
        raise ValueError("file: the path of a frontend file, from the project's root")
    suffix = Path(file).suffix
    if suffix == ".py":
        raise ValueError(f"{file}: covered answers for frontend files; Python comes with E11-F10-10")
    if suffix not in FRONTEND:
        raise ValueError(f"{file}: covered answers for .ts, .tsx, .js, .jsx, .mjs or .cjs files")
    path = (root / file).resolve()
    if not path.is_relative_to(root):
        raise ValueError(f"{file} is outside the project")
    if not path.is_file():
        raise ValueError(f"No file {file}")
    return path.relative_to(root).as_posix()


def _question(root: Path, args: dict) -> dict:
    unknown = sorted(set(args) - {"file", "function"})
    if unknown:
        raise ValueError(f"unknown argument {', '.join(unknown)}")
    name = args.get("function")
    if name is not None and (not isinstance(name, str) or not name):
        raise ValueError("function: a name of a function, component or hook in the file")
    request = {"file": _file(root, args.get("file"))}
    return request | ({"function": name} if name else {})


# routes and screens: what names the code's route or screen


def _segments(path: str) -> list[str]:
    return [part for part in re.split(r"[?#]", path, maxsplit=1)[0].split("/") if part]


def _any(segment: str) -> bool:
    return segment.startswith(":") or segment == "*" or (segment.startswith("[") and segment.endswith("]"))


def on_route(route: str, path: str) -> bool:
    """Does path (a walk's or a test's) go to route? A nested route (no leading /) matches the end of the path."""
    want, got = _segments(route), _segments(path)
    if not route.startswith("/"):
        got = got[-len(want) :] if want else ["(no path)"]
    return len(want) == len(got) and all(w == g or _any(w) for w, g in zip(want, got, strict=True))


def _loaded(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _strings(node) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict | list):
        for value in node.values() if isinstance(node, dict) else node:
            yield from _strings(value)


def _goes_to(paths: list[str], routes: list[str]) -> str | None:
    return next((path for path in paths if any(on_route(route, path) for route in routes)), None)


def _walk_paths(data) -> list[str]:
    steps = data.get("steps") if isinstance(data, dict) else None
    if not isinstance(steps, list):
        return []
    goes = [step.get("path") for step in steps if isinstance(step, dict) and step.get("do") == "goto"]
    return [path for path in goes if isinstance(path, str)]


def journeys(root: Path, routes: list[str]) -> list[Hit]:
    hits = []
    for path in sorted((root / WALKS).glob("*.json")):
        to = _goes_to(_walk_paths(_loaded(path)), routes)
        if to:
            hits.append(Hit(path.relative_to(root).as_posix(), "journey", why=f"journey: goes to {to}"))
    return hits


def _screen_of(path: Path, data) -> list[str]:
    named = SCREEN.fullmatch(path.stem)
    mockup = data.get("mockup") if isinstance(data, dict) else None
    return [found for found in (named and named.group(1), mockup) if isinstance(found, str)]


def _screen_why(path: Path, routes: list[str], screens: list[str]) -> str | None:
    data = _loaded(path)
    if data is None:
        return None
    screen = next((name for name in _screen_of(path, data) if name in screens), None)
    if screen:
        return f"screen test: screen {screen}"
    to = _goes_to([s for s in _strings(data) if s.startswith("/")], routes)
    return f"screen test: goes to {to}" if to else None


def screen_tests(root: Path, routes: list[str], screens: list[str]) -> list[Hit]:
    hits = []
    for path in sorted((root / SCREEN_TESTS).glob("*.json")):
        why = _screen_why(path, routes, screens)
        if why:
            hits.append(Hit(path.relative_to(root).as_posix(), "screen", why=why))
    return hits


def _reached(root: Path, request: dict) -> tuple[dict, list[Hit]]:
    reached = refactor_node.ask(root, "covered", request)
    imports = [Hit(t["test"], "import", tuple(t["via"])) for t in reached["tests"]]
    routes = [r["route"] for r in reached["routes"] if r["route"]]
    shown = journeys(root, routes) + screen_tests(root, routes, reached["screens"])
    return reached, imports + shown


def tests_for(root: Path, file: str, name: str | None = None) -> list[dict]:
    """The tests that reach a frontend file (or a function in it): imports first, then journeys and screen tests."""
    root = Path(root).resolve()
    request = _question(root, {"file": file} | ({"function": name} if name is not None else {}))
    return [hit.entry() for hit in _reached(root, request)[1]]


# coverage: what the frontend's Istanbul report says of the lines


def _package(root: Path, file: str) -> Path | None:
    here = (root / file).parent
    return next(
        (at for at in (here, *here.parents) if at.is_relative_to(root) and (at / "package.json").is_file()), None
    )


def _entry(data: dict, path: Path, rel: str) -> dict | None:
    """The report's entry of the file: by its path, or by its path in the package (a report written elsewhere)."""
    for key, value in data.items():
        where = value.get("path", key) if isinstance(value, dict) else None
        if isinstance(where, str) and (Path(where) == path or where.replace("\\", "/").endswith(f"/{rel}")):
            return value
    return None


def _ranges(lines: list[int]) -> str:
    spans: list[list[int]] = []
    for line in lines:
        if spans and line == spans[-1][1] + 1:
            spans[-1][1] = line
        else:
            spans.append([line, line])
    words = [f"{first}-{last}" if last > first else str(first) for first, last in spans]
    return ", ".join(words[:RANGES] + (["…"] if len(words) > RANGES else []))


def _runs(entry: dict, first: int, last: float) -> list[tuple[int, int]]:
    """(line, times run) of every statement that starts in the lines first to last."""
    runs = [(where["start"]["line"], entry["s"].get(key, 0)) for key, where in entry["statementMap"].items()]
    return [(line, times) for line, times in runs if first <= line <= last]


def _ran(entry: dict, unit: dict | None) -> str:
    first, last = (unit["start"], unit["end"]) if unit else (1, float("inf"))
    inside = _runs(entry, first, last)
    missed = sorted({line for line, times in inside if not times})
    ran = len(inside) - len([times for _, times in inside if not times])
    if not inside:
        return f"no statements in lines {first}-{last}." if unit else "no statements in it."
    if not missed:
        return f"all {len(inside)} statements ran."
    if not ran:
        return f"none of its {len(inside)} statements ran."
    return f"{ran} of {len(inside)} statements ran; not run: lines {_ranges(missed)}."


def coverage(root: Path, file: str, unit: dict | None) -> str:
    """What the report next to the file's package.json says of the unit's lines (the file's when unit is None)."""
    package = _package(root, file)
    if package is None:
        return "Coverage: no package.json above the file, so no coverage report."
    report = package / REPORT
    rel = report.relative_to(root).as_posix()
    if not report.is_file():
        return f"Coverage: no report ({rel}); run the frontend's tests with coverage (json reporter) to see what ran."
    data = _loaded(report)
    if not isinstance(data, dict):
        return f"Coverage: {rel} is no Istanbul JSON."
    old = " (older than the file)" if report.stat().st_mtime < (root / file).stat().st_mtime else ""
    entry = _entry(data, root / file, (root / file).relative_to(package).as_posix())
    if entry is None:
        return f"Coverage ({rel}{old}): the file is not in it: no test loaded it."
    return f"Coverage ({rel}{old}): {_ran(entry, unit)}"


# the answer's words


def _via(via: tuple) -> str:
    if not via:
        return " (directly)"
    shown = via if len(via) <= 3 else (*via[:2], "…", via[-1])
    return f" via {' > '.join(shown)}"


def _section(title: str, lines: list[str], room: int) -> list[str]:
    if not lines:
        return [f"{title}: none."]
    more = len(lines) - min(room, len(lines))
    return [f"{title} ({len(lines)}):", *lines[:room], *([f"… and {more} more."] if more else [])]


def _tests(hits: list[Hit]) -> list[str]:
    if not hits:
        return [f"Tests: {NONE}."]
    imports = [f"- {hit.test}{_via(hit.via)}" for hit in hits if hit.kind == "import"]
    shown = [f"- {hit.test} ({hit.why})" for hit in hits if hit.kind != "import"]
    return _section("Tests that import it, file by file", imports, SHOWN) + _section(
        "Journeys and screen tests", shown, max(0, SHOWN - len(imports))
    )


def _head(reached: dict) -> str:
    unit = reached.get("unit")
    what = f", {unit['name']} (lines {unit['start']}-{unit['end']})" if unit else ""
    return f"covered {reached['file']}{what}"


def _where(reached: dict) -> str:
    routes = [f"{r['route']} ({r['from']})" for r in reached["routes"] if r["route"]][:5]
    screens = ", ".join(reached["screens"][:5]) or "none"
    return f"Routes: {', '.join(routes) or 'none found in the code'}. Screens: {screens}."


def answer(root: Path, tool: str, args: dict) -> str:
    if tool != "covered":
        raise ValueError(f"unknown tool {tool}")
    root = Path(root).resolve()
    request = _question(root, args)
    reached, hits = _reached(root, request)
    said = [_head(reached), *_tests(hits), _where(reached), coverage(root, request["file"], reached.get("unit"))]
    return "\n".join(said)
