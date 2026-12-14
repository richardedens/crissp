"""The rewrite of the code over crissp's limits, proposed as backlog work (E11-F6-01): the crissp tool `complexity`.

    tool(root, args, backlog)   the proposal as text; with write: true (only after the product owner's yes) written
                                through the backlog's own writers (crissp/tool/backlog_files.py: epic, feature, item)

What it reads, never measures twice: results/quality.json (lib/quality.py; measured here when it is missing, without
the ratchet and without writing, lizard injectable) and results/architecture.json (lib/architecture.py; built when
missing): each module's layer, who imports it, the endpoints and screens it serves, the tests that reach it.

What it proposes: one epic "Readable code" (reused when the backlog has it open), a feature per area (a screen, or the
folder of a backend or other module), a PBI per function at 50 or more, else 30, else 16 (its score: the higher of its
cyclomatic and cognitive complexity). Each PBI carries the target shape (by the module's layer), the characterization
tests that pin today's behaviour first, the score before and after, and the parts that must stay green. Features in
the order users feel them (endpoints and screens served), then by their debt; PBIs by score. A function whose
"file::function" a backlog item already names is left out, so a re-run adds only what is new. It names the deadlines
of suites.json complexity.steps (E11-F6-02): one that has passed, and the next.

    stage_lines(root, items)    for stage (E11-F5-02, lib/stages.py): Build names the debt (the functions the quality
                                baseline holds over the limits), its trend (against the baseline's last other count in
                                git), the next open PBI of the Readable code epic and the next deadline; Plan offers
                                this tool when functions at the threshold have no PBI yet

Standard library only.
"""

import datetime
import json
import math
import re
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_graph
import architecture
import complexity_parts
import limits
import project
import quality

EPIC = "Readable code"
EPIC_HEAD = re.compile(rf"^# E\d+ · {EPIC}\s*$", re.MULTILINE)
BASELINE = "crissp/testsuite/quality-baseline.json"  # what the quality ratchet holds over the limits
HISTORY = 10  # the baseline's last changes looked at for its trend
THRESHOLDS = (50, 30, 16)  # a PBI per function at the first of these some function reaches
TARGET = 10  # the score each function of the rewrite stays under
SIZES = ((50, "L"), (30, "M"), (0, "S"))  # a PBI's size by the score it starts from
LISTED = 8  # tests and callers named in a PBI; the rest counted
# the target shape by the module's layer (lib/project.py LAYERS)
SHAPES = {
    "route": "the route only reads the request and answers; what it decides moves to a service, what it stores to a "
    "repository",
    "service": "the service keeps the steps in order, each step a function of its own; the rules in the domain, the "
    "data through a repository",
    "domain": "pure functions, one rule each, no I/O; a table instead of a chain of branches",
    "repository": "one query or write per function, no decisions",
    "screen": "the screen lays out its parts: a component per part, its state in a hook, its calls in the API client",
    "component": "one component one job: its parts as child components, its state in a hook",
    "hook": "a hook per concern, its logic in pure functions it calls",
    "store": "one action or selector per function, derived data in pure functions",
    "api": "one call per function, the parsing apart from the fetching",
    "other": "guard clauses instead of nesting, a table instead of a chain of branches, pure logic apart from I/O",
}


class Knot(NamedTuple):
    """A function over the limits: where it is and its scores."""

    file: str
    function: str
    line: int
    ccn: int
    cognitive: int

    @property
    def key(self) -> str:
        return f"{self.file}::{self.function}"

    @property
    def score(self) -> int:
        return max(self.ccn, self.cognitive)

    @property
    def measures(self) -> str:
        cognitive = f", cognitive complexity {self.cognitive}" if self.cognitive else ""
        return f"complexity {self.ccn}{cognitive}"


# E12-F1-02: what a rewrite PBI loads: simpler code, the refactor phase, tests that pin behaviour, not internals
FIELDS = ("title", "size", "why", "what", "done_when", "tests", "standards", "depends", "coder")  # what item writes
# E11-F12-02: who rewrites a function, by its file's language (complexity_parts.LANGUAGES, the one table of suffixes;
# a stylesheet is CSS); a file of neither kind: both
CODER = dict.fromkeys(("Python", "Go", "JVM", "C#"), "backend")
CODER |= dict.fromkeys(("JavaScript", "TypeScript", "Vue", "Svelte", "CSS"), "frontend")
STANDARDS = "QA-SIM-001, QA-SIM-002, QA-SIM-003, QA-FLOW-002, TEST-BEH-001, TEST-BEH-002"


def _merged(rows: list[tuple]) -> list[Knot]:
    """One knot per function from (file, function, line, measure, score) rows, the worst first."""
    found: dict[str, dict] = {}
    for file, function, line, measure, score in rows:
        entry = found.setdefault(f"{file}::{function}", {"file": file, "function": function, "line": line})
        entry[measure] = score
    knots = [Knot(**{"ccn": 0, "cognitive": 0, **entry}) for entry in found.values()]
    return sorted(knots, key=lambda k: (-k.score, k.key))


def knots(report: dict) -> list[Knot]:
    """The functions over the limits in results/quality.json (its complex and cognitive lists)."""
    rows = [(c["file"], c["function"], c.get("line", 0), "ccn", c["ccn"]) for c in report.get("complex", [])]
    rows += [
        (c["file"], c["function"], c.get("line", 0), "cognitive", c["cognitive"]) for c in report.get("cognitive", [])
    ]
    return _merged(rows)


def held(baseline: dict) -> list[Knot]:
    """The functions over the limits the quality ratchet holds (quality-baseline.json), without their lines."""
    kinds = (("complex", "ccn"), ("cognitive", "cognitive"))
    return _merged(
        [
            (*key.split("::", 1), 0, measure, score)
            for kind, measure in kinds
            for key, score in baseline.get(kind, {}).items()
        ]
    )


def threshold(found: list[Knot]) -> int | None:
    """The first threshold some function reaches, or None."""
    return next((t for t in THRESHOLDS if any(k.score >= t for k in found)), None)


def _backlog_text(items: list[dict]) -> str:
    """Every item's block on one line, a word wrapped after its hyphen joined again (as the writers wrap them)."""
    return " ".join(re.sub(r"-\n\s+", "-", i["block"]) for i in items).replace("\n", " ")


def named(knot: Knot, text: str) -> bool:
    """The backlog text names this function as file::function (not a longer name that starts the same)."""
    return re.search(rf"(?<![\w/.]){re.escape(knot.key)}(?!\w)", text) is not None


def unplanned(found: list[Knot], items: list[dict]) -> list[Knot]:
    text = _backlog_text(items)
    return [k for k in found if not named(k, text)]


class Place(NamedTuple):
    """Where a function sits on the architecture map."""

    area: str
    title: str
    layer: str
    serves: list[str]
    callers: list[str]
    tests: list[str]


class Map:
    """The architecture map (results/architecture.json), asked per file."""

    def __init__(self, found: dict) -> None:
        backend, frontend = found.get("backend") or {}, found.get("frontend") or {}
        self.modules = {m["id"]: m for m in backend.get("modules", []) + frontend.get("modules", [])}
        self.endpoints = backend.get("endpoints", [])
        self.routes = frontend.get("routes", [])
        self.flows = found.get("flows", [])
        self.edges = {rel: m.get("imports", []) for rel, m in self.modules.items()}

    def reaches(self, start: str, file: str) -> bool:
        return file == start or file in arch_graph.closure(start, self.edges)

    def endpoints_of(self, file: str) -> list[str]:
        """The endpoints whose module is this file or imports it, however deep."""
        return [e["id"] for e in self.endpoints if self.reaches(e["module"], file)]

    def screens_of(self, file: str, endpoints: list[str]) -> list[str]:
        """The screens whose flow reaches this file, or one of the endpoints it serves."""
        return [
            f"screen {f['route']}" for f in self.flows if file in f["modules"] or set(endpoints) & set(f["endpoints"])
        ]

    def callers(self, file: str) -> list[str]:
        importers = [rel for rel, imports in self.edges.items() if file in imports]
        through = [c for e in self.endpoints if e["module"] == file for c in e.get("callers", [])]
        return sorted({*importers, *through})

    def tests(self, knot: Knot) -> list[str]:
        """The tests that reach the function itself first, then its module's, then those of the modules above it."""
        found = self.modules.get(knot.file) or {}
        own = next((f.get("tests", []) for f in found.get("functions", []) if f["name"] == knot.function), [])
        return list(dict.fromkeys([*own, *found.get("tests", []), *found.get("reached", [])]))

    def area(self, file: str) -> tuple[str, str]:
        """(key, title): the screen a route shows, else the file's folder."""
        screens = [r["path"] for r in self.routes if r["screen"] == file]
        if screens:
            return file, f"Screen {', '.join(screens)}"
        folder = str(PurePosixPath(file).parent)
        return folder, folder

    def place(self, knot: Knot) -> Place:
        endpoints = self.endpoints_of(knot.file)
        serves = endpoints + self.screens_of(knot.file, endpoints)
        layer = (self.modules.get(knot.file) or {}).get("layer", "other")
        key, title = self.area(knot.file)
        return Place(key, title, layer, serves, self.callers(knot.file), self.tests(knot))


def _listed(names: list[str], none: str) -> str:
    if not names:
        return none
    more = f" and {len(names) - LISTED} more" if len(names) > LISTED else ""
    return ", ".join(names[:LISTED]) + more


def coder(file: str) -> str:
    """Who rewrites a function of this file: backend or frontend by its language, both for any other."""
    language = "CSS" if PurePosixPath(file).suffix == ".css" else complexity_parts.language(file)
    return CODER.get(language, "both")


def pbi(knot: Knot, place: Place) -> dict:
    """One PBI: the function's target shape, the tests that pin it first, its score before and after, what stays
    green."""
    parts = max(2, math.ceil(knot.score / TARGET))
    serves = f" Users reach it through {', '.join(place.serves)}." if place.serves else ""
    return {
        "key": knot.key,
        "score": knot.score,
        "title": f"{PurePosixPath(knot.file).name}::{knot.function} from {knot.score} to under {TARGET}",
        "size": next(size for floor, size in SIZES if knot.score >= floor),
        "why": f"{knot.key} is at {knot.measures}: past crissp's limits, hard to read and risky to change.{serves}",
        "what": f"{knot.key} (line {knot.line}, {place.layer} layer) becomes about {parts} functions, each under "
        f"{TARGET}: {SHAPES.get(place.layer, SHAPES['other'])}. Name the shape before the first line: each function, "
        f"what it owns, its layer. Stays green: {_listed(place.callers, 'no caller on the map')}.",
        "done_when": f"AC-1: characterization tests pin today's behaviour of {knot.function} first (red-green on the "
        f"split; a behaviour change only in its own commit). AC-2: {knot.function} and every function split from it "
        f"score under {TARGET} (before: {knot.measures}). AC-3: the quality ratchet lowers its baseline. AC-4: the tests "
        "that reach it stay green.",
        "tests": f"Characterization tests of {knot.function}, then the tests that reach it: "
        f"{_listed(place.tests, 'none on the map yet: write them first')}.",
        "standards": STANDARDS,
        "depends": "—",
        "coder": coder(knot.file),
    }


def _feature(title: str) -> dict:
    return {"title": title, "serves": [], "debt": 0, "pbis": []}


def features(chosen: list[Knot], found: Map) -> list[dict]:
    """A feature per area, the most felt first (endpoints and screens served), then the most debt; PBIs by score."""
    areas: dict[str, dict] = {}
    for knot in chosen:
        place = found.place(knot)
        area = areas.setdefault(place.area, _feature(place.title))
        area["serves"] = sorted({*area["serves"], *place.serves})
        area["debt"] += knot.score
        area["pbis"].append(pbi(knot, place))
    for area in areas.values():
        area["pbis"].sort(key=lambda p: (-p["score"], p["key"]))
    return sorted(areas.values(), key=lambda a: (-len(a["serves"]), -a["debt"], a["title"]))


def candidates(found: list[Knot], items: list[dict]) -> tuple[int | None, list[Knot], list[Knot]]:
    """The threshold, the functions at it or above, and those of them no backlog item names yet."""
    at = threshold(found)
    over = [k for k in found if at is not None and k.score >= at]
    return at, over, unplanned(over, items)


def propose(found: list[Knot], arch: dict, items: list[dict]) -> dict:
    """The proposal: the threshold, how many the backlog names already, the features with their PBIs."""
    at, over, chosen = candidates(found, items)
    return {
        "threshold": at,
        "over": len(over),
        "planned": len(over) - len(chosen),
        "features": features(chosen, Map(arch)),
    }


def _feature_lines(feature: dict) -> list[str]:
    serves = f" · users reach it through {', '.join(feature['serves'])}" if feature["serves"] else ""
    lines = [f"Feature {feature['title']} · debt {feature['debt']}{serves}"]
    for p in feature["pbis"]:
        lines += [f"  PBI [{p['size']}] {p['title']}", f"      {p['what']}", f"      {p['tests']}"]
    return lines


def render(proposal: dict) -> list[str]:
    if proposal["threshold"] is None:
        return ["No function is over crissp's limits: nothing to rewrite."]
    thresholds = ", ".join(map(str, THRESHOLDS))
    head = (
        f"{EPIC}: {_functions(proposal['over'])} at {proposal['threshold']} or more (the thresholds {thresholds}), "
        f"{proposal['planned']} already in the backlog."
    )
    if not proposal["features"]:
        return [head, "Nothing new to propose."]
    return [head, f"Epic {EPIC}:", *(line for f in proposal["features"] for line in _feature_lines(f))]


def _functions(n: int) -> str:
    return f"{n} function{'' if n == 1 else 's'}"


def deadlines(steps: list[dict], today: str, found: list[Knot]) -> list[str]:
    """E11-F6-02: the step that has passed (the strictest) and the next one, with the functions above each."""

    def above(step: dict) -> int:
        return sum(k.score > step["ceiling"] for k in found)

    late, coming = limits.passed(steps, today), limits.next_step(steps, today)
    lines = []
    if late:
        lines.append(
            f"Past due: {limits.step_text(late)} (suites.json complexity.steps): {_functions(above(late))} still "
            "above it, red in the quality step."
        )
    if coming:
        lines.append(f"Next deadline: {limits.step_text(coming)}: {_functions(above(coming))} above it now.")
    return lines


def _said_id(answer: str, said: list[str]) -> str:
    """The id a writer answered (E2 written to …), its answer kept for the reply."""
    said.append(answer)
    return answer.split()[0]


def _epic(root: Path, backlog, said: list[str]) -> str:
    """The open "Readable code" epic, or a new one."""
    for f in sorted(backlog.backlog_dir(root).glob("E*.md")):  # the open epics: done/ is a folder below
        m = backlog.EPIC.search(backlog.read(f))
        if m and m.group(2).strip() == EPIC:
            return m.group(1)
    why = (
        "The functions over crissp's limits of readable code, rewritten to shapes under 10 with today's behaviour "
        "pinned first, what users feel most first (proposed by the crissp tool complexity)."
    )
    return _said_id(backlog.epic(root, {"title": EPIC, "why": why}), said)


def _feature_id(root: Path, backlog, epic: str, feature: dict, *, said: list[str]) -> str:
    """The epic's open feature of this area, or a new one."""
    for ft in backlog.features(root):
        if ft["id"].startswith(f"{epic}-F") and ft["title"] == feature["title"] and ft["status"] != "done":
            return ft["id"]
    why = f"Readable code in {feature['title']}: the functions there over crissp's limits, under 10 each."
    return _said_id(backlog.feature(root, {"epic": epic, "title": feature["title"], "why": why}), said)


def write(root: Path, proposal: dict, backlog) -> list[str]:
    """The proposal written through the backlog's writers; what each answered."""
    said: list[str] = []
    epic = _epic(root, backlog, said)
    for feature in proposal["features"]:
        feature_id = _feature_id(root, backlog, epic, feature, said=said)
        for p in feature["pbis"]:
            fields = {k: p[k] for k in FIELDS}
            said.append(backlog.item(root, {"feature": feature_id, **fields}))
    return said


def _results(root: Path, name: str) -> dict | None:
    try:
        return json.loads((project.results(root) / name).read_text())
    except (OSError, ValueError):
        return None


def report(root: Path, run=None) -> dict:
    """results/quality.json, or the code measured now (nothing written)."""
    return _results(root, "quality.json") or quality.scores(root, run)


def architecture_map(root: Path) -> dict:
    """results/architecture.json, or the map built now (nothing written)."""
    return _results(root, "architecture.json") or architecture.build(root, project.load(root)["architecture"])


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    return done.stdout if done.returncode == 0 else ""


def _counted(text: str) -> int | None:
    """How many functions a quality baseline holds over the limits; None for what is no baseline."""
    try:
        return len(held(json.loads(text)))
    except (ValueError, AttributeError):
        return None


def trend(root: Path, now: int) -> int | None:
    """The count the baseline had before it last changed to another one (git), or None."""
    for commit in _git(root, "log", f"-{HISTORY}", "--format=%H", "--", BASELINE).split():
        was = _counted(_git(root, "show", f"{commit}:{BASELINE}"))
        if was not in (None, now):
            return was
    return None


def next_rewrite(root: Path, items: list[dict]) -> dict | None:
    """The PBI of the Readable code epic to build next: the one in doing, else the first to do."""
    files = {i["file"] for i in items if EPIC_HEAD.search(_text(root / i["file"]))}
    mine = [i for i in items if i["file"] in files]
    return next((i for s in ("doing", "todo") for i in mine if i["status"] == s), None)


def _text(path: Path) -> str:
    try:
        return path.read_text()
    except OSError:
        return ""


def _steps(root: Path) -> list[dict]:
    """The deadlines; none from a configuration that does not load (stage says where the work is all the same)."""
    try:
        return project.load(root)["complexity"]["steps"]
    except project.ConfigError:
        return []


def _build_lines(root: Path, items: list[dict], found: list[Knot], before: int | None) -> list[str]:
    moved = "" if before is None else f", {'down' if len(found) < before else 'up'} from {before}"
    pbi = next_rewrite(root, items)
    planned = f"Next rewrite: {pbi['id']} {pbi['title']}" if pbi else ""
    return [
        f"{EPIC}: {_functions(len(found))} over the limits{moved}.",
        planned or "No rewrite planned: the crissp tool complexity proposes one (stage Plan).",
        *deadlines(_steps(root), datetime.date.today().isoformat(), found),
    ]


def _plan_lines(found: list[Knot], items: list[dict]) -> list[str]:
    at, _, new = candidates(found, items)
    if not new:
        return []
    have = "has" if len(new) == 1 else "have"
    return [
        f"{_functions(len(new))} at {at} or more {have} no PBI yet: the crissp tool complexity proposes the rewrite "
        "(written with write: true after your yes)"
    ]


def stage_lines(root: Path, items: list[dict]) -> dict[str, list[str]]:
    """E11-F5-02: what Build and Plan say about the debt, read from the quality baseline (never measured here)."""
    text = _text(root / BASELINE)
    if not _counted(text):
        return {"build": [], "plan": []}
    found = held(json.loads(text))
    before = trend(root, len(found))
    return {"build": _build_lines(root, items, found, before), "plan": _plan_lines(found, items)}


def tool(root: Path, args: dict, backlog, run=None) -> str:
    """The crissp tool complexity: the proposal; written only with write: true."""
    asked = args.get("write", False)
    if not isinstance(asked, bool):
        raise ValueError("write is true or false (true only after the product owner's yes)")
    found = knots(report(root, run))
    proposal = propose(found, architecture_map(root), backlog.items(root))
    steps = project.load(root)["complexity"]["steps"]
    lines = render(proposal) + deadlines(steps, datetime.date.today().isoformat(), found)
    if not proposal["features"]:
        return "\n".join(lines)
    if not asked:
        return "\n".join(
            [
                *lines,
                "Nothing written: show this to the product owner; with their yes, call complexity with write: true.",
            ]
        )
    return "\n".join([*lines, "Written:", *write(root, proposal, backlog)])
