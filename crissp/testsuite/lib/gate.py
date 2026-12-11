"""Coverage gate: coverage may only go up.

    python3 crissp/testsuite/lib/gate.py                      check the last run against the baseline; raise the baseline where
                                                       coverage went up (the ratchet); exit 1 on any drop
    python3 crissp/testsuite/lib/gate.py --suites backend     only the suites that ran (crissp/check.sh runs what a
                                                       change touches); the others keep their baseline as it is
    python3 crissp/testsuite/lib/gate.py --accept "reason"    accept the current numbers as the new baseline, also where they went
                                                       down (e.g. tested code removed); the reason is kept in the baseline

Rules
- The suites are the steps crissp/testsuite/suites.json marks `gate` (lib/project.py), each with the sources its
  coverage measures; a file is named by its path in the project, however coverage.py named it.
- Total line and branch coverage of each suite may not drop. A suite the baseline does not name yet (the first full
  run) sets its baseline from that run.
- A file may not drop below its baseline; a file at 100% stays at 100%.
- A file that is new (not in the baseline) must be at 100% line and branch coverage: new code is fully tested.
- `# pragma: no cover` (and `# pragma: no branch`) only with a reason after a dash: `# pragma: no cover — why`.
- Diff coverage: every line added or changed since the commit the baseline was taken at (`commit` in the baseline) in
  those packages must be covered, and every branch that starts on such a line must be taken both ways. So a file at 85%
  cannot take 50 untested new lines. Lines coverage does not count (comments, blank lines, continuation lines) and lines
  excluded with `# pragma: no cover — reason` are ignored. Each uncovered changed line is reported as file:line.
  Without a recorded commit (the first run, or a repository without commits) the rule is skipped with a message, and
  the first green run with a commit records one.
  The changed lines come from `git diff -U0 -M <commit>` against the checked-out tree, the code coverage measured (in
  crissp/check.sh and crissp/check-all.sh that is exactly HEAD: they only run on committed code).
- Only a green run (or --accept with a reason) moves the baseline: its numbers, and (when every suite was checked) its
  commit; a run that moves no number leaves the file as it is. A run of some suites keeps the commit, so the next diff
  rule looks back at least as far: stricter, never laxer.

Writes results/gate.json (everything above, for whoever reads it) and results/gate.log (what it printed).
"""

import fnmatch
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project

# Set by configure() from the project's suites.json: where it is, and per gated suite what its coverage measures
# (SOURCES), the folder its coverage runs in (DIRS: coverage.py names files relative to it) and what it leaves out.
ROOT = Path(".")
RESULTS = ROOT / "results"
BASELINE = ROOT / "coverage-baseline.json"
SOURCES: dict[str, list[Path]] = {}
DIRS: dict[str, Path] = {}
OMIT: dict[str, list[str]] = {}
PRAGMA = re.compile(r"#\s*pragma:\s*no\s+(cover|branch)\b(.*)$")
EPSILON = 0.05  # rounding noise (percentages are compared at one decimal)


def configure(root: Path) -> None:
    """The gate for this project: its results, its baseline and the suites its configuration gates."""
    global ROOT, RESULTS, BASELINE, SOURCES, DIRS, OMIT
    gated = [s for s in project.load(root)["steps"] if s["gate"]]
    ROOT, RESULTS = root, project.results(root)
    BASELINE = root / "crissp" / "testsuite" / "coverage-baseline.json"
    SOURCES = {s["key"]: [root / x for x in s["sources"]] for s in gated}
    DIRS = {s["key"]: root / s["dir"] for s in gated}
    OMIT = {s["key"]: s["omit"] for s in gated}


def named(key: str, name: str) -> str:
    """A file as coverage.py named it (relative to where it ran, or absolute) → its path in the project."""
    path = Path(name) if Path(name).is_absolute() else DIRS.get(key, ROOT) / name
    try:
        return str(path.resolve().relative_to(ROOT.resolve()))
    except ValueError:
        return name  # outside the project: as it was named


def files_of(key: str) -> list[Path]:
    """The Python files a suite measures, without what it leaves out."""
    out = []
    for src in SOURCES[key]:
        for path in [src] if src.is_file() else sorted(src.rglob("*.py")):
            if not any(fnmatch.fnmatch(str(path), pattern) for pattern in OMIT.get(key, [])):
                out.append(path)
    return out


def pct(covered: int, total: int) -> float:
    return round(100 * covered / total, 2) if total else 100.0


def report(key: str) -> dict | None:
    """The suite's coverage JSON, its files named by their path in the project."""
    path = RESULTS / f"coverage-{key}.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text())
    data["files"] = {named(key, name): f for name, f in data["files"].items()}
    return data


def measure(key: str) -> dict | None:
    data = report(key)
    if data is None:
        return None
    files = {}
    for name, f in data["files"].items():
        s = f["summary"]
        files[name] = {
            "line": pct(s["covered_lines"], s["num_statements"]),
            "branch": pct(s.get("covered_branches", 0), s.get("num_branches", 0)),
        }
    t = data["totals"]
    return {
        "line": pct(t["covered_lines"], t["num_statements"]),
        "branch": pct(t.get("covered_branches", 0), t.get("num_branches", 0)),
        "files": files,
    }


def pragmas(suites: list[str]) -> tuple[list[dict], list[dict]]:
    """Every coverage exception in the code, and the ones without a reason."""
    found, bare = [], []
    for key in suites:
        for path in files_of(key):
            for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
                m = PRAGMA.search(line)
                if not m:
                    continue
                reason = m.group(2).strip().lstrip("—-–: ").strip()
                item = {"file": str(path.relative_to(ROOT)), "line": n, "kind": m.group(1), "reason": reason}
                found.append(item)
                if not reason:
                    bare.append(item)
    return found, bare


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", "-C", str(ROOT), "-c", "core.quotePath=false", *args], capture_output=True, text=True, check=False
    )


def head_commit() -> str | None:
    """The commit checked out at ROOT, or None when ROOT is not the top of a git checkout (or has no commit yet)."""
    top = git("rev-parse", "--show-toplevel")
    if top.returncode or Path(top.stdout.strip()).resolve() != ROOT.resolve():
        return None
    head = git("rev-parse", "--verify", "-q", "HEAD")
    return head.stdout.strip() if head.returncode == 0 else None


HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@")


def changed_lines(base: str, suites: list[str]) -> dict[str, set[int]]:
    """Lines added or changed since `base` in these suites' packages, per path relative to ROOT (a rename follows the file)."""
    packages = sorted({str(src.relative_to(ROOT)) for key in suites for src in SOURCES[key]})
    out = git("diff", "-U0", "-M", "--no-color", "--no-ext-diff", base, "--", *packages)
    if out.returncode:
        raise RuntimeError(out.stderr.strip() or "git diff failed")
    lines: dict[str, set[int]] = {}
    current = None
    for row in out.stdout.splitlines():
        if row.startswith("+++ "):
            target = row[4:].strip()
            current = None if target == "/dev/null" else target.removeprefix("b/")  # a deleted file adds nothing
        elif current and (m := HUNK.match(row)):
            start, count = int(m.group(1)), int(m.group(2) or 1)
            lines.setdefault(current, set()).update(range(start, start + count))  # count 0: lines only removed
    return lines


def skip_reason(base: str | None) -> str | None:
    """Why the diff rule cannot run (no baseline commit, no git checkout, a commit git lost), or None."""
    if not base:
        return "no baseline commit recorded yet (first run): the rule starts from the commit a green run records"
    if head_commit() is None:
        return "not a git checkout with a commit: the changed lines cannot be found"
    if git("cat-file", "-e", f"{base}^{{commit}}").returncode:
        return f"the baseline commit {base[:10]} is not in this checkout (history rewritten?): the rule cannot run"
    return None


def suite_of(path: str, suites: list[str]) -> str:
    """The suite whose sources hold this changed path."""
    return next(
        k
        for k in suites
        for src in SOURCES[k]
        if path == str(src.relative_to(ROOT)) or path.startswith(str(src.relative_to(ROOT)) + "/")
    )


def measured_files(path: str, suites: list[str], reports: dict) -> dict | None:
    """The coverage report's files of the suite that measures this changed path; None for a path the rule leaves
    alone: not Python, left out (tests), or that suite measured nothing (the gate already says so)."""
    key = suite_of(path, suites)
    if not path.endswith(".py") or reports[key] is None or (ROOT / path) not in files_of(key):
        return None
    return reports[key]["files"]


def missed_branches(f: dict, numbers: set[int], missing: set[int]) -> dict[int, list[int]]:
    """The branches from a changed line that are never taken (line → where they go); an uncovered line is reported
    once, as a line."""
    missed: dict[int, list[int]] = {}
    for src, dst in f.get("missing_branches", []):
        if src in numbers and src not in missing:
            missed.setdefault(src, []).append(dst)
    return missed


def file_diff(path: str, f: dict, numbers: set[int]) -> tuple[dict, list[dict]]:
    """One file's changed lines against its coverage: the counts, and each changed line or branch not covered."""
    missing = set(f.get("missing_lines", []))
    executable = numbers & (set(f.get("executed_lines", [])) | missing)
    taken = [src for src, _ in f.get("executed_branches", []) if src in numbers]
    missed = missed_branches(f, numbers, missing)
    row = {
        "lines": len(executable),
        "covered_lines": len(executable - missing),
        "branches": len(taken) + sum(len(d) for d in missed.values()),
        "covered_branches": len(taken),
    }
    uncovered = [{"file": path, "line": n, "what": "changed line not covered"} for n in sorted(executable & missing)]
    for n, dsts in sorted(missed.items()):
        to = ", ".join("the exit" if d < 0 else f"line {d}" for d in dsts)
        uncovered.append({"file": path, "line": n, "what": f"changed line: its branch to {to} is never taken"})
    return row, uncovered


def tally(result: dict, path: str, row: dict, uncovered: list[dict]) -> None:
    """Add one file's counts and its uncovered lines to the diff rule's result."""
    if row["lines"] or row["branches"]:
        result["files"][path] = row
    for name, value in row.items():
        result[name] += value
    result["uncovered"] += uncovered


def diff_coverage(base: str | None, suites: list[str] | None = None) -> dict:
    """Coverage of the lines (and the branches starting on them) changed since the baseline's commit."""
    suites = list(SOURCES) if suites is None else suites
    result: dict = {
        "base": base,
        "skipped": skip_reason(base),
        "lines": 0,
        "covered_lines": 0,
        "branches": 0,
        "covered_branches": 0,
        "percent": 100.0,
        "uncovered": [],
        "files": {},
    }
    if result["skipped"]:
        return result
    try:
        changed = changed_lines(base, suites)
    except RuntimeError as e:  # pragma: no cover — git diff failing on a commit cat-file just found
        result["skipped"] = f"git diff failed: {e}"
        return result
    reports = {key: report(key) for key in suites}
    for path, numbers in sorted(changed.items()):
        files = measured_files(path, suites, reports)
        if files is None:
            continue
        if path not in files:
            result["uncovered"].append(
                {"file": path, "line": min(numbers), "what": "changed, but not measured by coverage"}
            )
            continue
        tally(result, path, *file_diff(path, files[path], numbers))
    result["percent"] = pct(result["covered_lines"] + result["covered_branches"], result["lines"] + result["branches"])
    return result


METRICS = ("line", "branch")


def dropped(where: str, before: dict, now: dict) -> list[str]:
    """The line and branch coverage that went down from before to now, said for `where`."""
    return [
        f"{where} {metric} coverage dropped {before[metric]:.1f}% → {now[metric]:.1f}%"
        for metric in METRICS
        if now[metric] + EPSILON < before[metric]
    ]


def short_of_full(key: str, name: str, cov: dict) -> list[str]:
    """A new file below 100% lines or branches (new code is fully tested)."""
    if cov["line"] >= 100 and cov["branch"] >= 100:
        return []
    return [f"{key}: new file {name} is at {cov['line']:.1f}% lines / {cov['branch']:.1f}% branches (new code: 100%)"]


def went_up(old: dict, cov: dict) -> bool:
    return any(cov[metric] > old[metric] + EPSILON for metric in METRICS)


def judge_files(key: str, before: dict, now: dict) -> tuple[dict, list[str], list[str]]:
    """A suite's files (name → coverage) against their baseline: their next baseline, what dropped, what went up."""
    files, problems, raised = dict(before), [], []
    for name, cov in now.items():
        old = before.get(name)
        if old is None:
            problems += short_of_full(key, name, cov)
            files[name] = cov
            continue
        problems += dropped(f"{key}: {name}", old, cov)
        if went_up(old, cov):
            raised.append(
                f"{key}: {name} {old['line']:.1f}/{old['branch']:.1f} → {cov['line']:.1f}/{cov['branch']:.1f}"
            )
        files[name] = {metric: max(cov[metric], old[metric]) for metric in METRICS}
    for name in set(before) - set(now):
        files.pop(name, None)  # a removed file leaves the baseline
    return files, problems, raised


def judge_suite(key: str, now: dict, before: dict) -> tuple[dict, list[str], list[str]]:
    """One suite's coverage against its baseline: its next baseline (the ratchet), what dropped, what went up."""
    files, problems, raised = judge_files(key, before["files"], now["files"])
    entry = {metric: max(now[metric], before[metric]) for metric in METRICS} | {"files": files}
    return entry, dropped(f"{key}: total", before, now) + problems, raised


def judge_suites(suites: list[str], baseline: dict, accept_reason: str | None) -> tuple[dict, list[str], list[str]]:
    """Every suite that ran against the baseline: the suites' next baseline, the problems, what went up."""
    new_suites = dict(baseline.get("suites", {}))  # a suite that did not run keeps its baseline
    problems: list[str] = []
    raised: list[str] = []
    for key in suites:
        now = measure(key)
        if now is None:
            problems.append(f"{key}: no coverage measured (did the tests run?)")
            continue
        before = baseline.get("suites", {}).get(key)
        if before is None or accept_reason:
            new_suites[key] = now
            continue
        new_suites[key], wrong, up = judge_suite(key, now, before)
        problems += wrong
        raised += up
    return new_suites, problems, raised


def moved_baseline(baseline: dict, new_suites: dict, accept_reason: str | None, every: bool) -> dict:
    """The baseline a green run (or an acceptance) leaves: the new numbers, the acceptances, the commit."""
    history = baseline.get("accepted", [])
    if accept_reason:
        history.append({"at": time.strftime("%Y-%m-%d %H:%M"), "reason": accept_reason})
    moved = {"suites": new_suites, "accepted": history}
    commit = (head_commit() if every else None) or baseline.get("commit")
    if commit:
        moved["commit"] = commit  # the diff rule of the next run starts here
    return moved


def moves(baseline: dict, moved: dict, accept_reason: str | None, skipped: str | None) -> bool:
    """Whether the moved baseline is written.

    Only what moves is written: no baseline yet, an acceptance, a number that changed, or a commit the diff rule needs
    (none recorded yet, or one this checkout no longer knows). A run that moves no number keeps the file as it is (its
    older commit makes the next diff rule look back further: stricter, never laxer), so a green run never asks for a
    commit that only records a hash.
    """
    commit = moved.get("commit")
    lost = bool(commit and skipped and commit != baseline.get("commit"))  # none recorded, or one git lost
    numbers = moved["suites"] != baseline.get("suites", {})
    return not BASELINE.exists() or bool(accept_reason) or numbers or lost


def diff_said(diff: dict) -> str:
    """The diff coverage rule in one line."""
    if diff["skipped"]:
        return f"diff coverage: skipped: {diff['skipped']}"
    return (
        f"diff coverage since {diff['base'][:10]}: {diff['covered_lines']}/{diff['lines']} changed lines and "
        f"{diff['covered_branches']}/{diff['branches']} branches covered ({diff['percent']:.1f}%)"
    )


def summary(problems: list[str], raised: list[str], diff: dict, accept_reason: str | None) -> list[str]:
    """What the gate prints: the problems, what went up, the diff rule and the verdict."""
    out = [f"✗ {p}" for p in problems]
    if raised:
        out.append(f"↑ coverage went up in {len(raised)} file(s); baseline raised")
    out.append(diff_said(diff))
    verdict = "RED" if problems else "green"
    out.append("coverage gate: " + ("accepted: " + accept_reason if accept_reason else verdict))
    return out


def code_problems(bare: list[dict], diff: dict) -> list[str]:
    """Coverage exceptions without a reason, and changed code that is not covered."""
    return [
        f"{b['file']}:{b['line']}: '# pragma: no {b['kind']}' without a reason (write: # pragma: no {b['kind']} — why)"
        for b in bare
    ] + [f"{u['file']}:{u['line']}: {u['what']} (new and changed code is fully covered)" for u in diff["uncovered"]]


def write_results(record: dict, out: list[str]) -> None:
    """results/gate.json (everything, for whoever reads it), results/gate.log and the screen (what it said)."""
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "gate.json").write_text(json.dumps(record, indent=1))
    (RESULTS / "gate.log").write_text("\n".join(out) + "\n")
    print("\n".join(out))


def check(accept_reason: str | None = None, suites: list[str] | None = None) -> int:
    every = suites is None or set(suites) >= set(SOURCES)
    suites = list(SOURCES) if suites is None else [k for k in SOURCES if k in suites]
    baseline = json.loads(BASELINE.read_text()) if BASELINE.exists() else {"suites": {}}
    new_suites, problems, raised = judge_suites(suites, baseline, accept_reason)
    exceptions, bare = pragmas(suites)
    diff = diff_coverage(baseline.get("commit"), suites)
    problems += code_problems(bare, diff)
    ok = not problems
    if ok or accept_reason:  # only a green run (or an explicit acceptance) moves the baseline
        moved = moved_baseline(baseline, new_suites, accept_reason, every)
        if moves(baseline, moved, accept_reason, diff["skipped"]):
            BASELINE.write_text(json.dumps(moved, indent=1, sort_keys=True) + "\n")
    record = {
        "ok": ok or bool(accept_reason),
        "suites": suites,
        "problems": problems,
        "raised": raised,
        "exceptions": exceptions,
        "accepted": baseline.get("accepted", []),
        "diff": diff,
    }
    write_results(record, summary(problems, raised, diff, accept_reason))
    return 0 if record["ok"] else 1


def main(argv: list[str], root: Path | None = None) -> int:
    try:
        configure(root or project.root())
    except project.ConfigError as e:
        print(f"gate: {e}", file=sys.stderr)
        return 2
    args = argv[1:]
    reason = suites = None
    if "--accept" in args:
        i = args.index("--accept")
        reason = args[i + 1] if len(args) > i + 1 and args[i + 1].strip() else None
        if not reason:
            print("--accept needs a reason", file=sys.stderr)
            return 2
    if "--suites" in args:
        i = args.index("--suites")
        suites = [s for s in (args[i + 1] if len(args) > i + 1 else "").split(",") if s]
        unknown = [s for s in suites if s not in SOURCES]
        if not suites or unknown:
            print(f"--suites takes a comma-separated list of {', '.join(SOURCES)}", file=sys.stderr)
            return 2
    return check(reason, suites)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
