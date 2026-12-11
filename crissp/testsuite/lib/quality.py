"""Code quality the way Sonar measures it, held by a ratchet: complexity and duplication may only get better.

    python3 crissp/testsuite/lib/quality.py                   measure, compare with the baseline, lower it where the code
                                                              got better; exit 1 on a regression or a problem
    python3 crissp/testsuite/lib/quality.py --accept "why"    take the numbers as they are as the new baseline, with why

What it measures (suites.json `audit.quality`: paths, default ["app"]; exclude, globs on top of tests and vendored code;
duplicate_lines, default 10; the complexity limit is crissp's, lib/limits.py, or the project's stricter one):
- Complexity: the cyclomatic complexity of every function, by the pinned lizard (run through uv, as Semgrep is; it
  reads Python, JavaScript, TypeScript, Go, Java, C#, C/C++, Ruby, PHP, Rust, Swift, Scala, Lua and more). A function
  above the limit is complex.
- Duplication: the same `duplicate_lines` lines or more in two places, in one file or two, whatever their indent.
  Blank lines, comments and lines of only brackets do not count, so a run of closing braces is never a copy.

Deadlines (E11-F6-02, suites.json complexity.steps, lib/limits.py): past a step's date, a function still above its
ceiling (its cyclomatic or cognitive complexity) is red, named, whatever the baseline holds.

The ratchet (crissp/testsuite/quality-baseline.json, written by this step, never by hand): a complex function that is
new, or a complex function that got more complex, or more duplicated lines than the baseline, is a regression. Old code
does not block: the baseline holds what was there. A green run lowers the baseline where the code got better, so the
numbers only go down. The first run sets it.

Writes results/quality.json (for the dashboard's Code quality tile and the Complexity page, lib/quality_map.py), adds
the run to the page's trend (results/quality-history.jsonl, lib/quality_trend.py) and prints what it found.
"""

import csv
import datetime
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canary
import cognitive
import limits
import project
import quality_map
import quality_trend

LIZARD = "lizard==1.26.1"  # complexity per function, many languages (MIT); pinned, run through uv
COMPLEXITY = limits.CRISSP["ccn"].hard  # crissp's limit for one function (lib/limits.py)
DUPLICATE_LINES = 10  # Sonar's smallest copy
CODE = {
    ".py",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".vue",
    ".svelte",
    ".go",
    ".java",
    ".kt",
    ".cs",
    ".rb",
    ".php",
    ".rs",
    ".c",
    ".h",
    ".cc",
    ".cpp",
    ".hpp",
    ".swift",
    ".scala",
    ".lua",
}
EXCLUDE = (
    "*/tests/*",
    "*/test/*",
    "*/__tests__/*",
    "*/test_*.py",
    "*_test.py",
    "*_test.go",
    "*.test.*",
    "*.spec.*",
    "*/node_modules/*",
    "*/dist/*",
    "*/build/*",
    "*/vendor/*",
    "*/migrations/*",
    "*.min.js",
)
COMMENT = ("#", "//", "/*", "*", "<!--", "--")
MEANINGFUL = re.compile(r"[A-Za-z0-9_]")
FORGIVEN = re.compile(r"#\s*lizard\s+forgive", re.IGNORECASE)  # E11-F3-01: lizard leaves such a function uncounted


class QualityError(Exception):
    """A measurement that could not be made: said as a problem, never a pass."""


def runner(argv: list[str], cwd: Path) -> tuple[int, str, str]:
    try:
        done = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, check=False)  # a fixed argv
    except FileNotFoundError as e:
        return 127, "", str(e)
    return done.returncode, done.stdout, done.stderr


def _paths(conf: dict) -> list[str]:
    return conf.get("paths") or ["app"]


def absent(root: Path, conf: dict) -> list[str]:
    return [p for p in _paths(conf) if not (root / p).exists()]


def files(root: Path, conf: dict) -> list[str]:
    """The code to measure: tracked files (every file without git) under the paths, without tests and vendored code."""
    here = [p for p in _paths(conf) if (root / p).exists()]
    if not here:
        return []
    if (root / ".git").exists():
        out = subprocess.run(
            ["git", "ls-files", "-z", "--", *here], cwd=root, capture_output=True, text=True, check=False
        ).stdout
        found = [f for f in out.split("\0") if f]
    else:
        found = [str(f.relative_to(root)) for p in here for f in (root / p).rglob("*") if f.is_file()]
    skip = EXCLUDE + tuple(conf.get("exclude", []))
    return sorted(
        f for f in set(found) if Path(f).suffix in CODE and not any(fnmatch.fnmatch("/" + f, g) for g in skip)
    )


def complexity(root: Path, code: list[str], run) -> dict:
    """file::function → its worst cyclomatic complexity (and where), from lizard --csv."""
    if not code:
        return {}
    status, out, err = run(["uv", "tool", "run", "--quiet", "--from", LIZARD, "lizard", "--csv", *code], root)
    rows = [r for r in csv.reader(out.splitlines()) if len(r) >= 11]
    if status and not rows:
        raise QualityError(f"lizard could not run (exit {status}): {(err or out).strip()[-300:]}")
    found: dict[str, dict] = {}
    for r in rows:
        file, function, ccn, line = r[6].removeprefix("./"), r[7], int(r[1]), int(r[9])
        key, size = f"{file}::{function}", {"end": int(r[10]), "nloc": int(r[0]), "params": int(r[3])}
        if key not in found or ccn > found[key]["ccn"]:
            found[key] = {"file": file, "function": function, "line": line, **size, "ccn": ccn}
    return found


def canaries(run) -> list[str]:
    """E11-F3-02: the planted knots measured as the code is (lizard), and the cognitive measure and the suppression hunt
    on theirs; what was not caught. When lizard cannot run at all, the code's own measurement says so."""
    with tempfile.TemporaryDirectory(prefix="crissp-canary-") as tmp:
        for path, text in canary.KNOTS.items():
            (Path(tmp) / path).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / path).write_text(text, encoding="utf-8")
        try:
            measured = complexity(Path(tmp), list(canary.KNOTS), run)
        except QualityError:
            measured = None
    found: dict[str, list[dict]] = {}
    for entry in (measured or {}).values():
        found.setdefault(entry["file"], []).append(entry)
    return [*(canary.missed(found) if measured is not None else []), *canary.unproven()]


def forgiven(root: Path, code: list[str]) -> list[str]:
    """Each lizard forgive comment, as a problem: it would hide a function from the count (never silenced)."""
    return [
        f"{file} line {n}: a lizard forgive comment hides code from the count; remove it"
        for file in code
        for n, line in enumerate((root / file).read_text(errors="replace").splitlines(), 1)
        if FORGIVEN.search(line)
    ]


def _lines(root: Path, file: str) -> list[tuple[int, str]]:
    """The lines that count for duplication: (line number, the line without its indent and inner spacing)."""
    out = []
    for n, raw in enumerate((root / file).read_text(errors="replace").splitlines(), 1):
        line = " ".join(raw.split())
        if MEANINGFUL.search(line) and not line.startswith(COMMENT):
            out.append((n, line))
    return out


def _blocks(groups: set, size: int, lines: dict) -> list[dict]:
    """The copies as blocks: a run of windows that continue one another, one line further in every place, is one."""
    blocks = []
    for at in sorted(groups):
        if tuple((f, i - 1) for f, i in at) in groups:
            continue  # the same copy, one line further: counted with the block it continues
        length = size
        while tuple((f, i + length - size + 1) for f, i in at) in groups:
            length += 1
        blocks.append({"lines": length, "at": [[f, lines[f][i][0]] for f, i in at]})
    return blocks


def duplication(root: Path, code: list[str], size: int) -> dict:
    """Every run of `size` counted lines or more that is in two places or more."""
    lines = {f: _lines(root, f) for f in code}
    seen: dict[str, list[tuple[str, int]]] = {}
    for f, ls in lines.items():
        for i in range(len(ls) - size + 1):
            key = hashlib.sha1("\n".join(t for _, t in ls[i : i + size]).encode(), usedforsecurity=False).hexdigest()
            seen.setdefault(key, []).append((f, i))
    groups = {tuple(sorted(at)) for at in seen.values() if len(at) > 1}
    marked = {(f, j) for at in groups for f, i in at for j in range(i, i + size)}
    total = sum(len(ls) for ls in lines.values())
    return {
        "min_lines": size,
        "lines": len(marked),
        "of": total,
        "percent": round(100 * len(marked) / total, 1) if total else 0.0,
        "blocks": _blocks(groups, size, lines),
    }


def hard_to_read(root: Path, code: list[str], limit: int) -> tuple[dict, list[str]]:
    """file::function → its cognitive complexity, for every Python function above the limit (E11-F1-05); and the
    files that are not Python, as problems: never a silent pass."""
    found, problems = {}, []
    for file in (f for f in code if f.endswith(".py")):
        try:
            functions = cognitive.functions((root / file).read_text(errors="replace"))
        except SyntaxError:
            problems.append(f"{file} is not Python: its cognitive complexity could not be measured")
            continue
        for f in (f for f in functions if f["cognitive"] > limit):
            found[f"{file}::{f['function']}"] = {"file": file, **f}
    return found, problems


def long_files(root: Path, code: list[str], limit: int) -> dict:
    """file → its code lines (blank lines, comments and lines of only brackets left out), above the limit."""
    counted = {f: len(_lines(root, f)) for f in code}
    return {f: {"file": f, "lines": n} for f, n in counted.items() if n > limit}


# What the ratchet holds per function or file: (the score in a measured entry, its limit, what it measures, new, grown)
RATCHETED = {
    "complex": ("ccn", "ccn", "cyclomatic complexity", "too complex", "grew more complex"),
    "cognitive": ("cognitive", "cognitive", "cognitive complexity", "too hard to read", "grew harder to read"),
    "long_files": ("lines", "file_lines", "code lines", "too long", "grew longer"),
}


def _now(measured: dict) -> dict:
    now = {
        kind: {k: v[RATCHETED[kind][0]] for k, v in sorted(measured[kind].items())}
        for kind in RATCHETED
        if kind in measured
    }
    return {**now, "duplicated_lines": measured["duplication"]["lines"]}


def _worse(kind: str, now: dict, was: dict, held: dict) -> list[str]:
    _, limit, what, new, grown = RATCHETED[kind]
    out = []
    for key, score in now.items():
        before = was.get(key)
        if before is None:
            out.append(f"{key} is new and {new}: {what} {score} (at most {held[limit].hard})")
        elif score > before:
            out.append(f"{key} {grown}: {what} {score}, was {before}")
    return out


def _regressions(now: dict, baseline: dict, held: dict) -> list[str]:
    """Every function or file that is new above its limit or got worse, and more copies."""
    both = [kind for kind in RATCHETED if kind in now and kind in baseline]
    worse = [line for kind in both for line in _worse(kind, now[kind], baseline[kind], held)]
    if now["duplicated_lines"] > baseline["duplicated_lines"]:
        worse.append(f"more duplicated lines: {now['duplicated_lines']}, was {baseline['duplicated_lines']}")
    return worse


def judge(measured: dict, baseline: dict | None, held: dict | None = None) -> tuple[list[str], dict]:
    """The regressions against the baseline, and the baseline to keep (lowered where the code got better). A measure
    the baseline does not hold yet is taken as it is (a baseline from before E11-F1-05)."""
    now = _now(measured)
    if baseline is None:
        return [], now
    worse = _regressions(now, baseline, held or limits.CRISSP)
    if worse:
        return worse, baseline
    kept = {k: v for k, v in baseline.items() if k in now}
    return [], baseline if now == kept else now


def unheld(baseline: dict | None, measured: dict) -> list[str]:
    """The measures the baseline does not hold yet."""
    return [k for k in RATCHETED if k in measured and baseline is not None and k not in baseline]


def accepted(measured: dict, reason: str, on: str) -> dict:
    _, now = judge(measured, None)
    return {**now, "accepted": {"reason": reason, "on": on}}


def _found(report: dict) -> list[str]:
    """One line per complex function, long file and copy."""
    return [
        *(
            f"complex  {c['file']}::{c['function']}  cyclomatic complexity {c['ccn']} (line {c['line']})"
            for c in report["complex"]
        ),
        *(
            f"complex  {c['file']}::{c['function']}  cognitive complexity {c['cognitive']} (line {c['line']})"
            for c in report.get("cognitive", [])
        ),
        *(f"long     {f['file']}  {f['lines']} code lines" for f in report.get("long_files", [])),
        *(
            f"copy     {b['lines']} lines: " + ", ".join(f"{f} line {n}" for f, n in b["at"])
            for b in report["duplication"]["blocks"]
        ),
    ]


def _verdict(report: dict) -> str:
    d = report["duplication"]
    if report["problems"]:
        return "Not green: the quality could not be measured."
    if report["overdue"]:
        return (
            "Not green: a deadline in suites.json complexity.steps has passed with functions still above its "
            "ceiling: rewrite them (the crissp tool complexity proposes how)."
        )
    if report["regressions"]:
        return (
            "Not green: the code got worse. Simplify the function or remove the copy; for an honest reason "
            'take the numbers as they are: python3 crissp/testsuite/lib/quality.py --accept "why".'
        )
    if not report["files"]:
        return "Nothing to measure yet: none of the places suites.json names is here."
    return (
        f"{report['functions_over']} complex functions (above {report['threshold']}), "
        f"{d['percent']}% duplicated ({d['lines']} of {d['of']} lines): {report['baseline']}."
    )


def render(report: dict) -> str:
    return "\n".join(
        [
            f"Measured: {report['files']} files, {report['functions']} functions — {'; '.join(report['paths'])}",
            *(f"note     not there yet, not measured: {p}" for p in report["absent"]),
            *(f"PROBLEM  {p}" for p in report["problems"]),
            *_found(report),
            *(f"REGRESSION {r}" for r in report["regressions"]),
            *(f"OVERDUE  {o}" for o in report["overdue"]),
            *([f"clean parts: {', '.join(report['clean'])}"] if report.get("clean") else []),
            _verdict(report),
        ]
    )


def _measure(root: Path, conf: dict, held: dict, run) -> tuple[list[str], dict, dict, list[str]]:
    """The code, every function's complexity (by run: lizard), what is above the limits and the copies, and what could
    not be measured."""
    code, problems = files(root, conf), []
    try:
        functions = complexity(root, code, run)
    except QualityError as e:
        functions, problems = {}, [str(e)]
    unreadable, not_python = hard_to_read(root, code, held["cognitive"].hard)
    measured = {
        "complex": {k: v for k, v in functions.items() if v["ccn"] > held["ccn"].hard},
        "cognitive": unreadable,
        "long_files": long_files(root, code, held["file_lines"].hard),
        "duplication": duplication(root, code, conf.get("duplicate_lines", DUPLICATE_LINES)),
    }
    return code, functions, measured, problems + not_python + forgiven(root, code) + canaries(run)


def scores_of(functions: dict, measured: dict) -> dict[str, int]:
    """file::function → the higher of its cyclomatic complexity (every function) and its cognitive complexity (those
    over the limit)."""
    found = {key: entry["ccn"] for key, entry in functions.items()}
    for key, entry in measured["cognitive"].items():
        found[key] = max(found.get(key, 0), entry["cognitive"])
    return found


def overdue(steps: list[dict], today: str, scores: dict[str, int]) -> list[str]:
    """E11-F6-02: every function above the ceiling of the strictest step whose date has passed."""
    step = limits.passed(steps, today)
    if step is None:
        return []
    return [
        f"{key} is at {score}, above {step['ceiling']}: the step due {step['by']} (suites.json complexity.steps) "
        "has passed"
        for key, score in sorted(scores.items())
        if score > step["ceiling"]
    ]


CLEAN = "crissp/testsuite/clean-paths.json"  # E11-F2-02: the parts with nothing over the limits; the list only grows


def widest(paths) -> list[str]:
    """The parts that are not inside another one of them."""
    return sorted(p for p in set(paths) if not any(p.startswith(f"{q}/") for q in paths))


def _over(measured: dict) -> list[tuple[str, str]]:
    """Each function or file over the limits: (how it is named, its file)."""
    return [(key, entry["file"]) for kind in RATCHETED for key, entry in measured.get(kind, {}).items()]


def clean_parts(code: list[str], measured: dict) -> list[str]:
    """The widest folders whose code has nothing over the limits."""
    dirty = {file for _, file in _over(measured)}
    folders = {str(p) for f in code for p in Path(f).parents if str(p) != "."}
    return widest(d for d in folders if not any(f.startswith(f"{d}/") for f in dirty))


def _not_clean(recorded: list[str], measured: dict) -> list[str]:
    return [
        f"{key} is in {part}, a clean part, and a clean part stays clean (an accepted reason does not take it): "
        "simplify it"
        for key, file in _over(measured)
        for part in recorded
        if file.startswith(f"{part}/")
    ]


def keep_clean(root: Path, code: list[str], measured: dict) -> tuple[list[str], list[str]]:
    """What spoils a clean part, and the clean parts now (written when they grew)."""
    path = root / CLEAN
    recorded = json.loads(path.read_text())["clean"] if path.is_file() else []
    spoiled = _not_clean(recorded, measured)
    now = widest([*recorded, *clean_parts(code, measured)]) if not spoiled else recorded
    if now != recorded:
        path.write_text(json.dumps({"clean": now}, indent=1) + "\n")
    return spoiled, now


def _said(baseline: dict | None, keep: dict, new: list[str]) -> str:
    """What happened to the baseline, in words."""
    if baseline is None:
        return "baseline set"
    if new:
        return f"baseline set for: {', '.join(new)}"
    return "held" if keep == baseline else "the baseline went down"


def _ratchet(path: Path, measured: dict, held: dict, reason: str | None) -> tuple[list[str], str]:
    """Compare with the baseline (or take the numbers, with --accept) and write it when it moved."""
    baseline = json.loads(path.read_text()) if path.is_file() else None
    if reason:
        keep, said, regressions = (
            accepted(measured, reason, datetime.date.today().isoformat()),
            f"accepted ({reason})",
            [],
        )
    else:
        regressions, keep = judge(measured, baseline, held)
        said = _said(baseline, keep, unheld(baseline, measured) if not regressions else [])
    if keep != baseline:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(keep, indent=1) + "\n")
    return regressions, said


def _report(root: Path, conf: dict, code: list[str], functions: dict, *, measured: dict, held: dict) -> dict:
    """What was measured, for results/quality.json: the worst first."""
    return {
        "date": datetime.date.today().isoformat(),
        "paths": _paths(conf),
        "absent": absent(root, conf),
        "files": len(code),
        "functions": len(functions),
        "threshold": held["ccn"].hard,
        "complex": sorted(measured["complex"].values(), key=lambda c: (-c["ccn"], c["file"], c["function"])),
        "functions_over": len(measured["complex"]),
        "cognitive": sorted(measured["cognitive"].values(), key=lambda c: (-c["cognitive"], c["file"], c["function"])),
        "long_files": sorted(measured["long_files"].values(), key=lambda f: (-f["lines"], f["file"])),
        "limits": {name: held[name].hard for name in ("ccn", "cognitive", "file_lines")},
        "max_ccn": max((v["ccn"] for v in functions.values()), default=0),
        "duplication": measured["duplication"],
        **quality_map.report(root, functions, {f: len(_lines(root, f)) for f in code}, held),  # E11-F5-01
    }


def main(argv: list[str], root: Path | None = None) -> int:
    ok_call = len(argv) == 1 or (len(argv) == 3 and argv[1] == "--accept" and argv[2].strip())
    if not ok_call:
        print(__doc__, file=sys.stderr)
        return 2
    reason = argv[2].strip() if len(argv) == 3 else None
    root = root or project.root()
    try:
        loaded = project.load(root)
    except project.ConfigError as e:
        print(f"quality: {e}", file=sys.stderr)
        return 2
    conf = (loaded["audit"] or {}).get("quality") or {}
    held = loaded["complexity"]["limits"]  # E11-F1-01: crissp's, or the project's stricter ones
    code, functions, measured, problems = _measure(root, conf, held, runner)
    regressions, said, clean = ([], "held", []) if problems else _held_back(root, code, measured, held, reason=reason)
    late = overdue(loaded["complexity"]["steps"], datetime.date.today().isoformat(), scores_of(functions, measured))
    report = {
        **_report(root, conf, code, functions, measured=measured, held=held),
        "regressions": regressions,
        "problems": problems,
        "overdue": late,
        "baseline": said,
        "clean": clean,
        "ok": not (regressions or problems or late),
    }
    _write(root, report)
    return 0 if report["ok"] else 1


def _held_back(root: Path, code: list[str], measured: dict, held: dict, *, reason: str | None):
    """The regressions (the ratchet's and the clean parts'), what the baseline said, and the clean parts."""
    regressions, said = _ratchet(root / "crissp/testsuite/quality-baseline.json", measured, held, reason)
    spoiled, clean = keep_clean(root, code, measured)
    return regressions + spoiled, said, clean


def scores(root: Path, run=None) -> dict:
    """What results/quality.json holds, measured now without the ratchet and without writing (E11-F6-01: for the crissp
    tool complexity when the quality step has not run yet); run stands in for lizard."""
    loaded = project.load(root)
    conf = (loaded["audit"] or {}).get("quality") or {}
    held = loaded["complexity"]["limits"]
    code, functions, measured, problems = _measure(root, conf, held, run or runner)
    return {**_report(root, conf, code, functions, measured=measured, held=held), "problems": problems}


def _write(root: Path, report: dict) -> None:
    results = project.results(root)
    results.mkdir(parents=True, exist_ok=True)
    (results / "quality.json").write_text(json.dumps(report, indent=1) + "\n")
    quality_trend.record(root, report)  # E11-F5-01: the Complexity page's trend
    print(render(report))


if __name__ == "__main__":  # pragma: no cover — run by the quality step; main() is tested
    sys.exit(main(sys.argv))
