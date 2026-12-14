"""Turn the raw results (JUnit XML, coverage JSON, step log) and changes.json into results/data.js for the dashboard.

    python3 crissp/testsuite/lib/collect.py        (crissp/test.sh runs it; the live server too, when something changed)

What differs per product comes from its crissp/testsuite/suites.json (lib/project.py): its name and monogram, its steps
(each step's JUnit XML is results/<key>.xml, its test files are in the step's `tests` folders), which steps measure
coverage, and the E2E and journey texts. The backlog is read by the crissp tool itself; a PBI an approved UX design
became (its Depends line names the design: UX proposal <walk>#v<n>) links back to that design in the UX suite."""

import ast
import fnmatch
import importlib.util
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ENGINE = Path(__file__).resolve().parent
sys.path.insert(0, str(ENGINE))
import lint_ratchet  # noqa: E402
import movement  # noqa: E402
import project  # noqa: E402

TOOL = ENGINE.parents[1] / "tool" / "server.py"  # the crissp tool, beside this engine: the one backlog parser
UX_MARK = re.compile(r"UX\s+proposal\s+`([^`]+)`")
SPECIAL = ("e2e", "journeys")  # steps the dashboard shows on their own tabs, not among the unit tests
# F-41: how linters say how many problems they found: ruff and Biome, ESLint and Stylelint, shellcheck -f gcc (a line each)
LINT_COUNTS = (
    re.compile(r"^Found (\d+) errors?\b", re.MULTILINE),
    re.compile(r"^\u2716 (\d+) problems?\b", re.MULTILINE),
)
LINT_LINE = re.compile(r"^\S+:\d+:\d+: (?:error|warning|note|style|info):", re.MULTILINE)

# Set by configure() from the project: where it is, its configuration, and per step (label, test folders, its folder).
ROOT = Path(".")
RESULTS = ROOT / "results"
CONFIG: dict = {"product": "", "monogram": "", "texts": {}, "steps": []}
SUITES: dict[str, tuple[str, list[Path], Path]] = {}
COVERAGE: list[str] = []


def configure(root: Path) -> None:
    global ROOT, RESULTS, CONFIG, SUITES, COVERAGE
    ROOT, RESULTS, CONFIG = root, project.results(root), project.load(root)
    steps = [s for s in project.steps(CONFIG, root) if s["key"] != project.GATE]
    SUITES = {s["key"]: (s["label"], [root / t for t in s["tests"]], root / s["dir"]) for s in steps}
    COVERAGE = [s["key"] for s in steps if s["coverage"]]


def _docs(test_file: Path) -> dict[str, tuple[str, int]]:
    """Docstring and line of every test function in a file (what the test proves, where it is)."""
    try:
        tree = ast.parse(test_file.read_text(encoding="utf-8"))
    except (OSError, SyntaxError):
        return {}
    out = {"__module__": ((ast.get_docstring(tree) or "").strip(), 1)}
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test"):
            out[n.name] = ((ast.get_docstring(n) or "").strip(), n.lineno)
    return out


def _test_file(key: str, classname: str) -> tuple[str, Path]:
    """(module, file) of a JUnit classname ("tests.test_x", "test_x", "tests.test_x.TestCase"): the last part that is a
    file in one of the step's test folders, else the last part, in the first folder."""
    parts = classname.split(".") if classname else [""]
    folders = SUITES[key][1] or [SUITES[key][2]]
    for part in reversed(parts):
        for folder in folders:
            if (folder / f"{part}.py").is_file():
                return part, folder / f"{part}.py"
    return parts[-1], folders[0] / f"{parts[-1]}.py"


def _where(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return str(path)


def tests_of(key: str) -> list[dict]:
    path = RESULTS / f"{key}.xml"
    if not path.exists():
        return []
    docs: dict[str, dict] = {}
    out = []
    for case in ET.parse(path).getroot().iter("testcase"):  # noqa: S314 - pytest wrote it, in this run's results
        module, file = _test_file(key, case.get("classname", ""))
        if module not in docs:
            docs[module] = _docs(file)
        status, detail = "passed", ""
        for tag in ("failure", "error", "skipped"):
            el = case.find(tag)
            if el is not None:
                status = {"failure": "failed", "error": "failed", "skipped": "skipped"}[tag]
                detail = ((el.get("message") or "") + "\n" + (el.text or "")).strip()[-4000:]
        doc, line = docs[module].get(case.get("name"), ("", 0))
        out.append(
            {
                "suite": key,
                "module": module,
                "name": case.get("name"),
                "id": f"{module}::{case.get('name')}",
                "status": status,
                "time": round(float(case.get("time") or 0), 3),
                "doc": doc,
                "moduleDoc": docs[module].get("__module__", ("", 1))[0],
                "file": _where(file),
                "abs": str(file),
                "line": line,
                "detail": detail,
            }
        )
    return out


def coverage(key: str) -> dict | None:
    path = RESULTS / f"coverage-{key}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    base = SUITES[key][2]
    files = []
    for name, f in data["files"].items():
        s = f["summary"]
        full = (Path(name) if Path(name).is_absolute() else base / name).resolve()
        files.append(
            {
                "file": _where(full),
                "abs": str(full),
                "statements": s["num_statements"],
                "covered": s["covered_lines"],
                "missing": s["missing_lines"],
                "linePercent": _p(s["covered_lines"], s["num_statements"]),
                "branches": s.get("num_branches", 0),
                "branchesCovered": s.get("covered_branches", 0),
                "branchPercent": _p(s.get("covered_branches", 0), s.get("num_branches", 0)),
                "percent": round(s["percent_covered"], 1),
                "missingLines": f.get("missing_lines", []),
                "missingBranches": f.get("missing_branches", []),
            }
        )
    t = data["totals"]
    return {
        "percent": round(t["percent_covered"], 1),
        "statements": t["num_statements"],
        "covered": t["covered_lines"],
        "linePercent": _p(t["covered_lines"], t["num_statements"]),
        "branches": t.get("num_branches", 0),
        "branchesCovered": t.get("covered_branches", 0),
        "branchPercent": _p(t.get("covered_branches", 0), t.get("num_branches", 0)),
        "full": sum(1 for f in files if f["percent"] == 100),
        "files": sorted(files, key=lambda x: x["file"]),
    }


def _p(a: int, b: int) -> float:
    return round(100 * a / b, 1) if b else 100.0


def source(given) -> dict:
    """A change's source as {file, symbol} (F-19): a plain path is that file from the top (an empty symbol)."""
    if isinstance(given, str):
        return {"file": given, "symbol": ""}
    return {"file": given.get("file", ""), "symbol": given.get("symbol", "")}


def locate(file: str, symbol: str) -> dict:
    """The line of a symbol in a source file, with the code around it (so the dashboard shows the fix itself); a folder
    is found too, with its files (F-19)."""
    path = ROOT / file
    if path.is_dir():
        files = sorted(p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file())
        return {
            "file": file,
            "symbol": symbol,
            "line": 0,
            "found": True,
            "folder": True,
            "code": "\n".join(files[:40]),
            "abs": str(path),
        }
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"file": file, "symbol": symbol, "line": 0, "found": False, "code": "", "abs": str(path)}
    at = next((i for i, line in enumerate(lines) if symbol in line), None)
    if at is None:
        return {"file": file, "symbol": symbol, "line": 0, "found": False, "code": "", "abs": str(path)}
    indent = len(lines[at]) - len(lines[at].lstrip())
    end = at + 1
    while end < len(lines) and end - at < 36:  # the block that starts at the symbol: until the indentation falls back
        text = lines[end]
        if (
            text.strip()
            and len(text) - len(text.lstrip()) <= indent
            and not text.lstrip().startswith((")", "}", "]"))
            and end - at > 2
        ):
            break
        end += 1
    return {
        "file": file,
        "symbol": symbol,
        "line": at + 1,
        "found": True,
        "code": "\n".join(lines[at:end]).rstrip(),
        "abs": str(path),
    }


def _journeys() -> list[dict]:
    """Every journey per language as last recorded: verified, out of date (the screen changed) or never verified, with its
    steps and screenshots (paths as the dashboard reaches them) and, after a failure, the screen at that moment."""
    out = []
    for path in sorted((RESULTS / "journeys").glob("*/*/journey.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        base = f"../results/journeys/{doc['id']}/{doc['lang']}/"
        failure = RESULTS / "journeys-run" / doc["id"] / doc["lang"] / "failure.png"
        doc.update(
            base=base,
            failure=f"../results/journeys-run/{doc['id']}/{doc['lang']}/failure.png"
            if doc["status"] != "verified" and failure.exists()
            else None,
        )
        out.append(doc)
    return sorted(
        out,
        key=lambda d: (
            ("beginner", "professional", "advanced", "architect").index(d["level"]),
            d["order"],
            d["id"],
            d["lang"],
        ),
    )


def documented_by(journeys: list[dict]) -> dict[str, dict[str, set[str]]]:
    """Capability → the journeys that document it → their statuses (one per language)."""
    documenting: dict[str, dict[str, set[str]]] = {}
    for j in journeys:
        for cap_id in j.get("capabilities", []):
            documenting.setdefault(cap_id, {}).setdefault(j["id"], set()).add(j["status"])
    return documenting


def threats_applying(cap_id: str, threats: dict) -> list[str]:
    """The threats whose `applies` patterns match the capability."""
    return [
        x["id"]
        for b in threats.get("boundaries", [])
        for x in b["threats"]
        if any(fnmatch.fnmatch(cap_id, pattern) for pattern in x.get("applies", []))
    ]


def tested_status(cap: dict, failed: list[str]) -> str:
    if failed:
        return "failed"
    return "passed" if cap["tests"] else "untested"


def documented_status(docs: dict[str, set[str]]) -> str:
    """missing without a journey, passed when every language of every journey is verified, else failed."""
    if not docs:
        return "missing"
    return "passed" if set().union(*docs.values()) == {"verified"} else "failed"


def capability(cap: dict, by_ref: dict[str, list[dict]], threats: dict, docs: dict[str, set[str]]) -> dict:
    """One capability with its tests' result, the journeys that document it and the threats that apply to it."""
    tests = [t for ref in cap["tests"] for t in by_ref.get(ref, [])]
    failed = [t["id"] for t in tests if t["status"] == "failed"]
    return {
        **cap,
        "testCount": len(cap["tests"]),
        "failed": failed,
        "tested": tested_status(cap, failed),
        "journeys": sorted(docs),
        "threats": threats_applying(cap["id"], threats),
        "documented": documented_status(docs),
    }


def _capabilities(by_ref: dict[str, list[dict]], threats: dict, journeys: list[dict] | None = None) -> list[dict]:
    """Each capability with the tests that exercised it (and their result), the journeys that document it and the threats
    that apply to it. An empty column is visible on purpose."""
    path = RESULTS / "capabilities.json"
    if not path.exists():
        return []
    documenting = documented_by(journeys or [])
    return [
        capability(cap, by_ref, threats, documenting.get(cap["id"], {}))
        for cap in json.loads(path.read_text(encoding="utf-8"))
    ]


def _steps() -> list[dict]:
    """The steps of the last run with their logs: steps.json as a list, or steps.jsonl plus each step's log."""
    listed = (
        json.loads((RESULTS / "steps.json").read_text(encoding="utf-8")) if (RESULTS / "steps.json").exists() else []
    )
    if isinstance(listed, list):
        return listed
    lines = (
        (RESULTS / "steps.jsonl").read_text(encoding="utf-8").splitlines() if (RESULTS / "steps.jsonl").exists() else []
    )
    steps = [json.loads(line) for line in lines if line.strip()]
    for s in steps:
        log = RESULTS / f"{s['key']}.log"
        s.setdefault("log", log.read_text(errors="replace", encoding="utf-8")[-20000:] if log.exists() else "")
    return steps


def is_lint(key: str) -> bool:
    """A lint step runs no tests: its key is lint or ends in -lint (backend-lint, frontend-lint, python-lint)."""
    return key == "lint" or key.endswith("-lint")


SECURITY = (
    "audit",
    "secrets",
    "sast",
    "dast",
    "licenses",
)  # F-73: the scans lib/audit.py runs (CVEs and misconfigurations,
# secrets, unsafe code, the running app, licences)
QUALITY = "quality"  # F-142: lib/quality.py, complexity and duplication, on a tile of its own
BLOCKING_LINE = re.compile(r"^BLOCKING\b", re.MULTILINE)


def is_security(key: str) -> bool:
    return key in SECURITY


def not_tests(key: str) -> bool:
    """A step that runs no tests (a lint or a scan): the dashboard shows it on its own tile, not as a suite of 0 tests."""
    return is_lint(key) or is_security(key) or key == QUALITY


def blocking_findings(log: str, status: str) -> int | None:
    """How many findings of a scan block the release: lib/audit.py writes one BLOCKING line each. A failed scan that lists
    none gives None: the scanner may not have run at all."""
    found = len(BLOCKING_LINE.findall(log))
    return found if found or status == "passed" else None


def lint_problems(log: str, status: str) -> int | None:
    """How many problems a lint step found, from its log; a passed step that says no number found none (a clean ESLint
    prints nothing). A failed step that says no number gives None: the linter may not have run at all."""
    for pattern in LINT_COUNTS:
        found = pattern.search(log)
        if found:
            return int(found.group(1))
    lines = len(LINT_LINE.findall(log))
    if lines:
        return lines
    return 0 if status == "passed" else None


def _not_tests(steps: list[dict], keep, count, field: str) -> list[dict]:
    """The project's lint steps (F-41) or scans (F-73), each with its state in the last run and what it found."""
    ran = {s.get("key") or s.get("name"): s for s in steps}
    out = []
    for key, (label, _, _) in SUITES.items():
        if keep(key):
            step = ran.get(key)
            status = step.get("status", "not run") if step else "not run"
            out.append(
                {
                    "key": key,
                    "label": label,
                    "status": status,
                    field: count(step.get("log", ""), status) if step else None,
                    "seconds": step.get("seconds") if step else None,
                }
            )
    return out


def _lint_exceptions() -> dict:
    """F-153: the lint rules this project switched off, each with why, by whom and since when; never silent."""
    off, problems = lint_ratchet.exceptions(ROOT)
    return {"off": off, "problems": problems}


def _product() -> dict:
    """What the page needs to name this product: from suites.json, plus the Claude sessions when they were built."""
    out = {k: CONFIG[k] for k in ("product", "monogram", "texts")}
    out.update(coverageKeys=COVERAGE, unitSuites=[k for k in SUITES if k not in SPECIAL and not not_tests(k)])
    summary = RESULTS / "sessions" / "summary.json"
    if summary.exists():
        out["sessions"] = {"href": "../results/sessions/index.html", **json.loads(summary.read_text(encoding="utf-8"))}
    return out


def backlog_tool():
    """The crissp tool's module (crissp/tool/server.py), loaded from beside this engine."""
    spec = importlib.util.spec_from_file_location("crissp_for_the_board", TOOL)
    crissp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(crissp)
    return crissp


def with_movement(item: dict, moved: dict[str, list[dict]]) -> None:
    """A PBI with how it moved on the board, since when it stands where it is, and the UX design it came from."""
    item["moves"] = moved.get(item["id"], [])
    item["since"] = item["moves"][-1]["at"] if item["moves"] else None
    mark = UX_MARK.search(item["block"])
    if mark:  # a PBI an approved UX design became links back to it
        item["ux"] = mark.group(1)


def epic_of(crissp, path: Path, features: list[dict], items: list[dict]) -> dict | None:
    """One epic file as the board shows it: its features with their PBIs, and its PBIs from before features."""
    m = crissp.EPIC.search(crissp.read(path))
    if not m:
        return None
    epic = m.group(1)
    return {
        "id": epic,
        "title": m.group(2).strip(),
        "file": str(path.relative_to(ROOT)),
        "done": path.parent.name == "done",
        "features": [
            {**ft, "pbis": [i for i in items if i["id"].startswith(ft["id"] + "-")]}
            for ft in features
            if ft["id"].startswith(epic + "-F")
        ],
        "items": [i for i in items if re.fullmatch(rf"{epic}-\d+", i["id"])],
    }


def open_rows(rows: list[dict], columns: tuple[str, ...]) -> list[dict]:
    """Findings or decisions, their cells named by the columns (a short row still has every column)."""
    n = len(columns)
    return [dict(zip(columns, (r["cells"] + [""] * n)[:n], strict=False), id=r["id"], file=r["file"]) for r in rows]


def _backlog() -> dict | None:
    """The backlog for the board, read by the crissp tool itself (crissp/tool/server.py: one parser, never a second):
    every epic with its features and their PBIs, and the PBIs from before features. None without the tool."""
    if not TOOL.exists():
        return None
    crissp = backlog_tool()
    features, items = crissp.features(ROOT), crissp.items(ROOT)
    moved = movement.moves(ROOT, crissp)  # E3-F2-01: how the board moved, from git and the working tree
    for i in items:
        with_movement(i, moved)
    epics = [epic_of(crissp, f, features, items) for f in crissp.epic_files(ROOT)]
    return {
        "epics": [e for e in epics if e],
        "statuses": list(crissp.STATUSES),
        "recent": movement.recent(moved, {i["id"]: i["title"] for i in items}),
        "findings": open_rows(crissp.open_findings(ROOT), ("seen", "observation", "goes_to")),  # F-32: on the board
        "decisions": open_rows(crissp.open_decisions(ROOT), ("question", "options", "recommendation")),
        "decided": open_rows([r for r in crissp.rows(ROOT, "DECISIONS.md") if r["taken"]], ("decision", "date")),
    }


def _ref(ref: str) -> str:
    """A test reference as the results name it: `test_x.py::test_y` and `test_x.py` mean `test_x::test_y` and `test_x`."""
    file, sep, name = ref.partition("::")
    return file.removesuffix(".py") + sep + name


def _status(found: list[dict]) -> str:
    if not found:
        return "missing"
    return "failed" if any(t["status"] == "failed" for t in found) else "passed"


def references(tests: list[dict]) -> dict[str, list[dict]]:
    """Every name a test answers to (its module, its id, a parametrised test's base name, an e2e test's name) → the
    tests."""
    by_ref: dict[str, list[dict]] = {}
    for t in tests:
        if t["suite"] == "e2e":
            by_ref.setdefault("e2e:" + t["name"], []).append(t)
            continue
        by_ref.setdefault(t["module"], []).append(t)
        by_ref.setdefault(t["id"], []).append(t)
        if "[" in t["id"]:  # a parametrised test also answers to its base name
            by_ref.setdefault(t["id"].split("[", 1)[0], []).append(t)
    return by_ref


def read_json(path: Path, default):
    """A JSON file of the project, or `default` when it is not there."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def proof_of(ref: str, key: str, by_ref: dict[str, list[dict]]) -> dict:
    """What a reference proves: the tests that answer to its key, and their status."""
    found = by_ref.get(key, [])
    return {"ref": ref, "tests": [t["id"] for t in found], "status": _status(found)}


def worst(proof: list[dict], unproven: str) -> str:
    """The worst status of the proof (failed, then missing, else passed); `unproven` without any proof."""
    if not proof:
        return unproven
    statuses = {p["status"] for p in proof}
    return next((s for s in ("failed", "missing") if s in statuses), "passed")


def change_entry(change: dict, by_ref: dict[str, list[dict]], shots: list[str]) -> dict:
    """A recorded change with its sources found, its proof (unit and e2e tests), its verdict and its screenshots."""
    proof = [proof_of(ref, _ref(ref), by_ref) for ref in change["tests"]]
    proof += [proof_of(ref, "e2e:" + ref, by_ref) | {"e2e": True} for ref in change.get("e2e", [])]
    return {
        **change,
        "sources": [locate(**source(s)) for s in change.get("sources", [])],
        "proof": proof,
        "verdict": worst(proof, "missing"),
        "screenshots": [s + ".png" for s in change.get("screenshots", []) if s + ".png" in shots],
    }


def proven_threats(threats: dict, by_ref: dict[str, list[dict]]) -> dict:
    """The threat model with each threat's proof and status (untested without tests)."""
    for boundary in threats["boundaries"]:
        for threat in boundary["threats"]:
            threat["proof"] = [proof_of(ref, ref, by_ref) for ref in threat["tests"]]
            threat["status"] = worst(threat["proof"], "untested")
    return threats


def screenshots() -> list[str]:
    """The e2e screenshots of the last run, by name."""
    shot_dir = RESULTS / "e2e" / "shots"
    return sorted(p.name for p in shot_dir.glob("*.png")) if shot_dir.exists() else []


def suite_summary(tests: list[dict], key: str) -> dict:
    """One suite's counts: its tests, how many passed, failed and were skipped, and how long they took."""
    mine = [t for t in tests if t["suite"] == key]
    return {
        "label": SUITES[key][0],
        "tests": len(mine),
        "passed": sum(t["status"] == "passed" for t in mine),
        "failed": sum(t["status"] == "failed" for t in mine),
        "skipped": sum(t["status"] == "skipped" for t in mine),
        "time": round(sum(t["time"] for t in mine), 1),
    }


def dashboard_data() -> dict:
    """Everything the dashboard shows, read from the last run's results and the project's records."""
    tests = [t for key in SUITES for t in tests_of(key)]
    by_ref = references(tests)
    suite = ROOT / "crissp" / "testsuite"
    manifest = read_json(suite / "changes.json", {"changes": []})
    shots = screenshots()
    steps = _steps()
    threats = proven_threats(read_json(suite / "threats.json", {"boundaries": []}), by_ref)
    journeys = _journeys()
    return {
        "generatedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
        "root": str(ROOT),
        "steps": steps,
        "suites": {k: suite_summary(tests, k) for k in SUITES if not not_tests(k)},
        "lint": _not_tests(steps, is_lint, lint_problems, "problems"),
        "lintExceptions": _lint_exceptions(),
        "security": _not_tests(steps, is_security, blocking_findings, "blocking"),
        "tests": tests,
        "coverage": {k: coverage(k) for k in COVERAGE},
        "changes": [change_entry(c, by_ref, shots) for c in manifest["changes"]],
        "gaps": manifest.get("gaps", []),
        "gate": read_json(RESULTS / "gate.json", None),
        "quality": read_json(RESULTS / "quality.json", None),
        "threats": threats,
        "capabilities": _capabilities(by_ref, threats, journeys),
        "journeys": journeys,
        "screenshots": shots,
        "backlog": _backlog(),
        **_product(),
    }


def write_data(data: dict) -> None:
    """results/data.js: the data as the dashboard's page loads it."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "data.js").write_text(
        "window.SUITE = " + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";\n", encoding="utf-8"
    )


def say(data: dict) -> None:
    """What was collected, in one line, and each source a change names that was not found."""
    tests, changes, steps = data["tests"], data["changes"], data["steps"]
    failed = sum(t["status"] == "failed" for t in tests) + sum(s.get("status") == "failed" for s in steps)
    print(f"dashboard data: {len(tests)} tests, {len(changes)} changes, {failed} failures")
    for c in changes:
        for s in c["sources"]:
            if not s["found"]:
                print("  source not found:", f"{c['id']}: {s['file']} · {s['symbol']}")


def main(root: Path | None = None) -> int:
    try:
        configure(root or project.root())
    except project.ConfigError as e:
        print(f"dashboard data: {e}", file=sys.stderr)
        return 1
    data = dashboard_data()
    write_data(data)
    say(data)
    return 0


if __name__ == "__main__":  # pragma: no cover — run as a script by crissp/test.sh; main() is tested
    sys.exit(main())
