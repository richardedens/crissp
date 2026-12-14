"""check_refactor (E11-F10-08): one refactor step proven in seconds, instead of a full run per step.

    answer(root, "check_refactor", {"files": [...]?}, deps)   what the step did, as compact text
    changed(root)                                              the TypeScript and JavaScript files changed since HEAD
                                                               (git diff HEAD and the untracked ones; before the first
                                                               commit every file); LookupError outside git
    judged(rel, scores, held)                                  what went up, what is over, what games the counter,
                                                               what the lint found
    tested(root, files, deps)                                  the covering tests run, and what that said

For the changed files (or those named): their score against HEAD (lib/refactor_score.py: the kit's ESLint with
crissp's config, so its lint findings too), each new function judged as the commit hook judges it (lib/touch.py's
gamed, with lib/gaming.py: part1, helper2), and the tests that cover them (the covered tool's tests_for,
lib/refactor_covered.py, through the registry) run with the project's runner: vitest or jest, from the package.json
nearest the test, only those test files, with a timeout. Its report is written outside the project. It never moves
the release certificate or a baseline, and writes nothing in the project. Standard library only.
"""

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline_limits
import refactor_node
import refactor_score
import refactor_tools
import touch

TIMEOUT = 60  # seconds: a tool call's budget is about a minute
RUNNERS = {  # a test runner → its arguments to run only these test files and write its JSON report to out
    "vitest": lambda out, tests: ["run", "--reporter=json", f"--outputFile={out}", *tests],
    "jest": lambda out, tests: ["--json", f"--outputFile={out}", "--runTestsByPath", *tests],
}
UNKNOWN = (
    "tests: not run: the covered tool is not in this crissp yet (E11-F10-03), so the tests that cover these files "
    "are not known"
)
TOOLS = [
    {
        "name": "check_refactor",
        "description": (
            "Prove one refactor step in seconds: for the TypeScript and JavaScript files changed since HEAD (or "
            "those named) it runs the frontend tests that cover them, lints them with crissp's config and scores "
            "them against HEAD: what went up, what is still over the limits, and a split that only games the counter "
            "(part1, helper2). Call it after each step of a refactor, before the next one and before you commit. "
            "It writes nothing."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "the files, from the project's folder (default: those changed since HEAD)",
                }
            },
            "additionalProperties": False,
        },
    }
]


def _covered():
    return refactor_tools.loaded().get("covered")


class Deps(NamedTuple):
    """How score.mjs runs (refactor_node.Tools), how a test runner runs, and the covered tool's module (None: not
    there); tests stand in for each."""

    node: refactor_node.Tools
    run: Callable[..., subprocess.CompletedProcess]
    covered: Callable[[], object]


REAL = Deps(refactor_node.REAL, subprocess.run, _covered)


def _git(root: Path, *argv: str) -> list[str] | None:
    done = subprocess.run(["git", *argv], cwd=root, capture_output=True, text=True, check=False)
    return done.stdout.splitlines() if done.returncode == 0 else None


def changed(root: Path) -> list[str]:
    untracked = _git(root, "ls-files", "--others", "--exclude-standard")
    if untracked is None:
        raise LookupError("check_refactor needs a git repository to find the changed files: name them instead")
    diff = _git(root, "diff", "HEAD", "--name-only", "--relative", "--diff-filter=d")
    tracked = diff if diff is not None else _git(root, "ls-files", "--cached")
    return sorted(set(tracked) | set(untracked))


def _scripts(root: Path, args: dict) -> tuple[list[str], list[str]]:
    """The files to check, and the changed Python files left out."""
    named = args.get("files")
    if named is not None:
        if not isinstance(named, list):
            raise ValueError("files must be a list of paths, from the project's folder")
        return [refactor_score.script(root, f) for f in named], []
    found = changed(root)
    scripts = [f for f in found if Path(f).suffix in refactor_score.SUFFIXES and (root / f).is_file()]
    return scripts, [f for f in found if f.endswith(".py")]


class Judged(NamedTuple):
    up: list[str]
    over: list[str]
    gamed: list[str]
    lint: list[str]


def _up(key: str, rows: list) -> list[str]:
    went = [r for r in rows if r.head is not None and r.now is not None and r.now > r.head]
    return [f"{key} {r.label} {r.head} → {r.now}" for r in went]


def _over(key: str, rows: list, new: bool) -> list[str]:
    return [f"{key} {r.label} {r.now} > {r.limit}{' (new)' if new else ''}" for r in refactor_score.over(rows)]


def judged(rel: str, scores: dict, held: dict[str, int]) -> Judged:
    before, now = touch.keyed(scores["head"] or []), touch.keyed(scores["now"])
    out = Judged([], [], [], [])
    for key, unit in now.items():
        rows = refactor_score.judged(unit, before.get(key), held)
        out.up.extend(_up(key, rows))
        out.over.extend(_over(key, rows, key not in before))
        out.gamed.extend(filter(None, [touch.gamed(key, before, now, (rel, None, ""))]))
    out.lint.extend(f"{f['line']}:{f['column']} {f['rule']}: {f['message']}" for f in scores["findings"])
    return out


def _file_said(rel: str, found: Judged) -> list[str]:
    if not any(found):
        return [f"{rel}: nothing went up, nothing over, the lint is clean"]
    lines = [rel]
    lines += [f"  {name}: {'; '.join(items)}" for name, items in (("went up", found.up), ("over", found.over)) if items]
    return [*lines, *(f"  gamed: {g}" for g in found.gamed), *(f"  lint: {f}" for f in found.lint)]


DID_NOT_RUN = "the tests did not run"


class Tested(NamedTuple):
    """What the tests said, as lines; how many failed; and why there is no verdict of theirs (None: they ran)."""

    lines: list[str]
    failures: int = 0
    not_run: str | None = None


class Group(NamedTuple):
    runner: str
    folder: Path
    tests: list[str]


def _runner_of(root: Path, test: str) -> tuple[str, Path] | None:
    folder = (root / test).parent
    while folder.is_relative_to(root):
        manifest = folder / "package.json"
        if manifest.is_file():
            data = json.loads(manifest.read_text(encoding="utf-8") or "{}")
            deps = {**data.get("dependencies", {}), **data.get("devDependencies", {})}
            hit = next((name for name in RUNNERS if name in deps), None)
            if hit:
                return hit, folder
        folder = folder.parent
    return None


def _binary(root: Path, group: Group) -> Path | None:
    """The runner in the test's package, or hoisted into a folder above it in the project."""
    folder = group.folder
    while folder.is_relative_to(root):
        found = folder / "node_modules" / ".bin" / group.runner
        if found.is_file():
            return found
        folder = folder.parent
    return None


def _groups(root: Path, tests: list[str]) -> tuple[list[Group], list[str]]:
    groups: dict[tuple[str, Path], Group] = {}
    lost = []
    for test in tests:
        found = _runner_of(root, test)
        if found is None:
            lost.append(f"  {test}: no vitest or jest in a package.json above it")
            continue
        group = groups.setdefault(found, Group(*found, []))
        group.tests.append((root / test).relative_to(found[1]).as_posix())
    return list(groups.values()), lost


def _failures(root: Path, report: dict) -> list[str]:
    said = []
    for result in report.get("testResults", []):
        name = Path(result["name"]).relative_to(root).as_posix()
        failed = [a for a in result.get("assertionResults", []) if a.get("status") == "failed"]
        said += [f"  - {name} > {a['fullName']}: {_first(a.get('failureMessages'))}" for a in failed]
        if not failed and result.get("status") == "failed":
            said.append(f"  - {name}: {_first([result.get('message', '')])}")
    return said


def _first(messages: list[str] | None) -> str:
    text = (messages or [""])[0].strip()
    return text.splitlines()[0][:160] if text else "failed"


def _report(root: Path, group: Group, run) -> dict | str:
    """The runner's JSON report, or why there is none."""
    binary = _binary(root, group)
    if binary is None:
        where = group.folder.relative_to(root).as_posix()
        return f"{group.runner} is not installed (node_modules/.bin/{group.runner}): npm install in {where}"
    with tempfile.TemporaryDirectory(prefix="crissp-check-") as tmp:
        out = Path(tmp) / "report.json"
        argv = [str(binary), *RUNNERS[group.runner](str(out), group.tests)]
        env = dict(os.environ) | {"CI": "1"}
        try:
            done = run(argv, cwd=group.folder, capture_output=True, text=True, timeout=TIMEOUT, env=env, check=False)
        except subprocess.TimeoutExpired:
            return f"{group.runner} took over {TIMEOUT} s"
        if not out.is_file():
            said = " ".join(f"{done.stdout} {done.stderr}".split())[-300:]
            return f"{group.runner} wrote no report (exit {done.returncode}): {said}"
        return json.loads(out.read_text(encoding="utf-8"))


def _ran(root: Path, group: Group, run) -> Tested:
    report = _report(root, group, run)
    if isinstance(report, str):
        return Tested([f"  {report}"], not_run=DID_NOT_RUN)
    failures = _failures(root, report)
    where = group.folder.relative_to(root).as_posix()
    head = (
        f"tests ({group.runner} in {where}): {len(group.tests)} files, {report.get('numTotalTests', 0)} tests, "
        f"{report.get('numFailedTests', 0)} failed"
    )
    return Tested([head, *failures], len(failures))


def _covering(root: Path, files: list[str], module) -> tuple[list[str], list[str]]:
    """The test files that import these files, and the others that reach them (journeys, screens), each once."""
    found = [hit for rel in files for hit in module.tests_for(root, rel)]
    imports = sorted({hit["test"] for hit in found if hit["kind"] == "import"})
    others = sorted({(hit["test"], hit["kind"]) for hit in found if hit["test"] not in imports})
    return imports, [f"  not run here: {test} ({kind}: crissp ux)" for test, kind in others]


def tested(root: Path, files: list[str], deps: Deps) -> Tested:
    module = deps.covered()
    if module is None:
        return Tested([UNKNOWN], not_run=DID_NOT_RUN)
    imports, others = _covering(root, files, module)
    if not imports:
        return Tested(
            ["tests: none cover these files: pin them first (the pin tool)", *others], not_run="no test covers them"
        )
    groups, lost = _groups(root, imports)
    runs = [_ran(root, g, deps.run) for g in groups]
    stopped = bool(lost) or any(r.not_run for r in runs)
    lines = [*lost, *(line for r in runs for line in r.lines), *others]
    return Tested(lines, sum(r.failures for r in runs), DID_NOT_RUN if stopped else None)


def _verdict(found: list[Judged], tests: Tested) -> str:
    counts = {
        "went up": sum(len(j.up) for j in found),
        "over": sum(len(j.over) for j in found),
        "gamed": sum(len(j.gamed) for j in found),
        "lint finding": sum(len(j.lint) for j in found),
        "test failures": tests.failures,
    }
    said = [f"{n} {what}" for what, n in counts.items() if n] + ([tests.not_run] if tests.not_run else [])
    if said:
        return f"not done: {', '.join(said)}"
    return "done: nothing went up, nothing over, nothing gamed, the lint is clean, the covering tests pass"


def answer(root: Path, tool: str, args: dict, deps: Deps = REAL) -> str:
    files, python = _scripts(root, args)
    if not files:
        return "check_refactor: no TypeScript or JavaScript file changed since HEAD"
    held = baseline_limits.held(root)
    scores = refactor_score.scored(root, files, None, deps.node)
    found = [judged(s["file"], s, held) for s in scores]
    left = f" (Python comes with E11-F10-10: {', '.join(python)} left out)" if python else ""
    tests = tested(root, files, deps)
    lines = [f"check_refactor: {len(files)} files against HEAD{left}"]
    lines += [line for s, j in zip(scores, found, strict=True) for line in _file_said(s["file"], j)]
    return "\n".join([*lines, *tests.lines, "", _verdict(found, tests)])
