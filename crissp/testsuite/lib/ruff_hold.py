"""The hold on ruff's findings, per function (E11-F1-02, D-06): the knots a part has do not block, a new one does.

    <ruff --output-format json> | python3 crissp/testsuite/lib/ruff_hold.py judge <folder> [--complete]
    <ruff --output-format json> | python3 crissp/testsuite/lib/ruff_hold.py start <folder>

ruff's findings are counted per function and rule (the innermost function or class a finding is in, `<module>`
outside one) in crissp/testsuite/lint-baseline.json, under the folder's name, as "functions" (the frontend's folders
there are lib/lint_ratchet.py's, per file). judge: a function the baseline names keeps up to its count of a rule; one
more, or a function it does not name (a new one, a renamed one), is red. A file may change without its old knots
blocking: lizard's ratchet (lib/quality.py) holds them from growing. A --complete run (every file, not the hook's staged
ones) that is green with fewer shrinks the baseline; it never grows. Without a baseline every finding is red. start:
the folder's baseline from what ruff finds now, once (refused when it has one: it only shrinks).

E12-F1-06: the part records the limits it was taken at ("limits": {"functions": ...}; none: the limits before E12-F1-04). When
crissp's limits are stricter (lib/baseline_limits.py), start (crissp repair --yes) and the first green --complete run
take in the findings of the limit rules as they are, once, and record the new limits; the hook holds them until then.
Standard library only.
"""

import ast
import json
import os
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline_limits
import canary
import lint_ratchet

MODULE = "<module>"
DEFINES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
USAGE = (
    "usage: ruff_hold.py judge <folder> [--complete] [--canary <file>] | start <folder> [--canary <file>]"
    "   (ruff's JSON report on stdin) | knot   (writes the planted knot)"
)
CANARY = "crissp_canary_knot.py"  # the planted knot's name: steps.sh and python_lint.py put it beside the code
KNOT = canary.KNOTS["crissp-canary/knot.py"]
MISSED = (
    "ruff did not catch the planted knot (complexity 20): its complexity rule (C901) is off or looser than crissp's"
)


def spans(source: str) -> list[tuple[int, int, str]]:
    """Every function and class: its first line (its decorators'), its last and its dotted name, outer ones first."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    out: list[tuple[int, int, str]] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, DEFINES):
                walk(child, prefix)
                continue
            first = min([child.lineno, *(d.lineno for d in child.decorator_list)])
            out.append((first, child.end_lineno or child.lineno, prefix + child.name))
            walk(child, f"{prefix}{child.name}.")

    walk(tree, "")
    return out


def where(found: list[tuple[int, int, str]], line: int) -> str:
    """The innermost function or class a line is in, else the module."""
    inside = [name for first, last, name in found if first <= line <= last]
    return inside[-1] if inside else MODULE


def relative(path: Path, folder: Path) -> str:
    try:
        return path.resolve().relative_to(folder.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def findings(report: list[dict], folder: Path) -> list[dict]:
    """ruff's findings, each with its file (in the folder), rule, function, place and message."""
    known: dict[Path, list] = {}
    out = []
    for hit in report:
        path, line = Path(hit["filename"]), hit["location"]["row"]
        if path not in known:
            known[path] = spans(path.read_text(encoding="utf-8")) if path.is_file() else []
        out.append(
            {
                "file": relative(path, folder),
                "rule": hit.get("code") or "syntax",
                "where": where(known[path], line),
                "line": line,
                "col": hit["location"]["column"],
                "message": hit["message"],
            }
        )
    return out


def key(finding: dict) -> str:
    return f"{finding['file']}::{finding['where']}"


def counts(found: list[dict]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for f in found:
        rules = out.setdefault(key(f), {})
        rules[f["rule"]] = rules.get(f["rule"], 0) + 1
    return out


def baseline_of(found: list[dict]) -> dict:
    return {"functions": {k: dict(sorted(v.items())) for k, v in sorted(counts(found).items())}}


def why(found: dict, n: int, was: int) -> str:
    if not was:
        return f"new: the baseline holds no {found['rule']} in {found['where']}"
    return f"{n} of {found['rule']} in {found['where']}, the baseline holds {was}"


def function(found: list[dict], name: str, rules: dict[str, int], was: dict) -> tuple[list[dict], dict[str, int]]:
    """One function's counts against what the baseline holds of it: what blocks (each with why), and what it keeps."""
    blocking, kept = [], {}
    for rule, n in rules.items():
        if n <= was.get(rule, 0):
            kept[rule] = n
            continue
        mine = [f for f in found if key(f) == name and f["rule"] == rule]
        blocking += [{**f, "why": why(f, n, was.get(rule, 0))} for f in mine]
    return blocking, kept


def taking(known: dict | None, hard: dict[str, int]) -> bool:
    """E12-F1-06: the folder's functions part was taken at looser limits than these: its limit rules' findings are
    taken in, once. A folder without the part has none to take in (start writes it whole)."""
    return lint_ratchet.limits_untaken({"": known or {}}, "", "functions", hard)


def allowance(rules: dict[str, int], was: dict[str, int]) -> dict[str, int]:
    """What a function holds after a take-in: the baseline's counts, and its limit rules' findings as they are now."""
    return was | {r: max(n, was.get(r, 0)) for r, n in rules.items() if baseline_limits.limit_rule(r)}


def with_taken(known: dict, found: list[dict]) -> dict:
    """E12-F1-06: the folder's baseline with every function's limit rules' findings taken in, as they are now."""
    held = known.get("functions") or {}
    taken = {name: allowance(rules, held.get(name, {})) for name, rules in counts(found).items()}
    return {**known, "functions": dict(sorted((held | {k: v for k, v in taken.items() if v}).items()))}


def hold(found: list[dict], held: dict) -> tuple[list[dict], dict]:
    """Every function's counts against what the baseline holds of it: what blocks, and what each keeps."""
    blocking, kept = [], {}
    for name, rules in counts(found).items():
        more, mine = function(found, name, rules, held.get(name, {}))
        blocking += more
        if mine:
            kept[name] = dict(sorted(mine.items()))
    return blocking, kept


def total(functions: dict[str, dict[str, int]]) -> int:
    """How many findings the functions hold, every rule counted."""
    return sum(n for rules in functions.values() for n in rules.values())


def judge(found: list[dict], known: dict | None, complete: bool) -> tuple[list[dict], int, dict | None]:
    """What blocks (each with why), how many findings the baseline holds, and the shrunk baseline (None: as it is)."""
    held = (known or {}).get("functions")  # None: no baseline of functions yet, every finding blocks
    blocking, kept = hold(found, held or {})
    allowed = total(kept)
    if blocking or not complete or held is None:
        return blocking, allowed, None
    tighter = {"functions": dict(sorted(kept.items()))}
    return [], allowed, (tighter if tighter["functions"] != held else None)


class Place(NamedTuple):
    """The project, the folder's name in the lint baseline, and the limits that hold for it now."""

    root: Path
    name: str
    hard: dict[str, int]


def place(folder: Path, root: Path) -> Place:
    return Place(root, lint_ratchet.key_of(folder, root), baseline_limits.held(root))


UNTAKEN = "the findings over crissp's stricter limits are held until crissp repair --yes takes them in"


def written(at: Place, functions: dict, take: bool) -> str:
    """Write the functions part (and, after a take-in, the limits it holds at now); what to say."""
    lint_ratchet.put(at.root, at.name, "functions", functions)
    if not take:
        return f"the baseline shrank ({lint_ratchet.BASELINE}: commit it)"
    lint_ratchet.record_limits(at.root, at.name, "functions", at.hard)
    return f"took in the findings over crissp's stricter limits, once ({lint_ratchet.BASELINE}: commit it)"


def verdict(report: list[dict], folder: Path, root: Path, complete: bool) -> tuple[list[str], list[str]]:
    """What blocks, as lines, and what to say besides; a shrunk or taken-in baseline is written. At stricter limits
    than the folder's record, its limit rules' findings are held as they are (E12-F1-06), and a complete green run
    writes them in."""
    at, found = place(folder, root), findings(report, folder)
    known = lint_ratchet.load(root).get(at.name)
    take = taking(known, at.hard)
    against = with_taken(known, found) if take else known
    blocking, allowed, tighter = judge(found, against, complete)
    write = tighter or (against if take and complete and not blocking else None)
    notes = [f"{allowed} finding(s) held by {lint_ratchet.BASELINE}"] if allowed else []
    lines = [f"{b['file']}:{b['line']}:{b['col']}: {b['rule']} {b['message']} ({b['why']})" for b in blocking]
    return lines, notes + settled(at, write, take)


def settled(at: Place, write: dict | None, take: bool) -> list[str]:
    """What happened to the baseline: written (shrunk or taken in), held until the take-in, or nothing."""
    if write is not None:
        return [written(at, write["functions"], take)]
    return [UNTAKEN] if take else []


def whole(at: Place, found: list[dict]) -> int:
    """The folder's baseline from what ruff finds now, at the limits that hold."""
    functions = baseline_of(found)["functions"]
    lint_ratchet.put(at.root, at.name, "functions", functions)
    lint_ratchet.record_limits(at.root, at.name, "functions", at.hard)
    print(
        f"ruff: the lint baseline of {at.name} holds {total(functions)} finding(s) ({lint_ratchet.BASELINE}: commit it)"
    )
    return 0


def start(report: list[dict], folder: Path, root: Path) -> int:
    """Write the folder's baseline once, or take in the limit rules' findings once at stricter limits."""
    at, found = place(folder, root), findings(report, folder)
    known = lint_ratchet.load(root).get(at.name)
    if (known or {}).get("functions") is None:
        return whole(at, found)
    if not taking(known, at.hard):
        print(f"ruff: {at.name} has its baseline already ({lint_ratchet.BASELINE}): it only shrinks")
        return 1
    against = with_taken(known, found)
    blocking, _, tighter = judge(found, against, complete=True)
    for b in blocking:
        print(f"{b['file']}:{b['line']}:{b['col']}: {b['rule']} is no limit rule: fix it ({b['why']})")
    if blocking:
        print(f"ruff: nothing taken in for {at.name}")
        return 1
    print(f"ruff: {at.name}: {written(at, (tighter or against)['functions'], take=True)}")
    return 0


def read_report() -> list[dict] | None:
    try:
        report = json.loads(sys.stdin.read())
    except ValueError:
        return None
    return report if isinstance(report, list) else None


def caught(report: list[dict], planted: Path | None) -> tuple[list[dict], list[str]]:
    """The report without the planted knot, and the problem when ruff missed it (none when no knot was planted)."""
    if planted is None:
        return report, []
    mine = [f for f in report if Path(f.get("filename", "")).resolve() == planted.resolve()]
    rest = [f for f in report if f not in mine]
    return rest, [] if any(f.get("code") == "C901" for f in mine) else [MISSED]


def option(argv: list[str], name: str) -> str | None:
    """The value after an option, None without it."""
    at = argv.index(name) if name in argv else -1
    return argv[at + 1] if 0 <= at < len(argv) - 1 else None


def judged(report: list[dict], folder: Path, root: Path, complete: bool) -> int:
    lines, notes = verdict(report, folder, root, complete)
    for line in lines:
        print(line)
    said = "; ".join(notes)
    print(f"ruff: {len(lines)} finding(s)" if lines else f"ruff: clean{'; ' + said if said else ''}")
    return 1 if lines else 0


def main(argv: list[str], env: dict) -> int:
    if argv[:1] == ["knot"]:
        sys.stdout.write(KNOT)
        return 0
    if len(argv) < 2 or argv[0] not in ("judge", "start"):
        print(USAGE, file=sys.stderr)
        return 2
    folder = Path(argv[1]).resolve()
    root = lint_ratchet.root_of(folder, env)
    report = read_report()
    if report is None:
        print("ruff wrote no report: it could not run (what it said is above)")
        return 1
    planted = option(argv, "--canary")
    report, problems = caught(report, Path(planted) if planted else None)
    for problem in problems:
        print(problem)
    if problems:
        return 1
    if argv[0] == "start":
        return start(report, folder, root)
    return judged(report, folder, root, "--complete" in argv[2:])


if __name__ == "__main__":  # run by lib/steps.sh (ruff_check); main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
