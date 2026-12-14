"""Each changed function judged before it lands (E11-F2-01): legacy code can neither block a fix nor grow.

The commit hook (lib/hook.py: the staged changes against HEAD) and crissp check (every change since the last green
commit) hand their changes here. For every changed code file that the quality step measures (suites.json
audit.quality.paths, without tests and vendored code), both versions are measured in one run of the pinned lizard
(cyclomatic complexity, lines, parameters) and, for Python, by lib/cognitive.py (cognitive complexity). Functions are
matched by file and name (a renamed function is a new one; the same name twice is told apart by its place: f, f#2):

- a new function must be within the hard limits (lib/limits.py, or the project's stricter ones);
- a changed function that was within them must stay within them;
- a changed function that was already over them must get strictly simpler on one measure and worse on none (with
  suites.json complexity.on_touch "strict": within the limits);
- an untouched function is the quality step's ratchet's, not this;
- a new function that only games the counter is refused (lib/gaming.py: part1, helper2, a pass-through).

What cannot be measured stops the commit: never a silent pass. A refusal says how to split, never how to silence.
Standard library only (lizard runs through uv, as the quality step runs it).
"""

import csv
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canary
import cognitive
import gaming
import project
import quality
import quality_files

MEASURES = {  # what the hook judges per function: its name in limits.py → how a person reads it
    "ccn": "cyclomatic complexity",
    "cognitive": "cognitive complexity",
    "nloc": "lines",
    "params": "parameters",
}
SIMPLER = ("ccn", "cognitive", "nloc", "params")  # one of these must go down for a touched legacy function (AC-14)
ADVICE = (
    "Split it along its responsibilities: take one job out (a step, a case, a part of the screen) into its own "
    "function, component or hook, with a test that pins its behaviour first; guard clauses instead of nesting, a table "
    "instead of a chain of branches. Raising a limit or a disable comment is refused: the agreement's Readable code."
)


def run_lizard(files: dict[str, str]) -> dict[str, list[dict]]:
    """Every function in each file (its path → its text), measured by the pinned lizard in one run."""
    with tempfile.TemporaryDirectory(prefix="crissp-touch-") as tmp:
        for path, text in files.items():
            (Path(tmp) / path).parent.mkdir(parents=True, exist_ok=True)
            (Path(tmp) / path).write_text(text, encoding="utf-8")
        argv = ["uv", "tool", "run", "--quiet", "--from", quality.LIZARD, "lizard", "--csv", *files]
        status, out, err = quality.runner(argv, Path(tmp))
    rows = [r for r in csv.reader(out.splitlines()) if len(r) >= 11]
    if status and not rows:
        raise quality.QualityError(f"lizard could not run (exit {status}): {(err or out).strip()[-300:]}")
    found: dict[str, list[dict]] = {path: [] for path in files}
    for r in rows:
        found.setdefault(r[6].removeprefix("./"), []).append(
            {
                "name": r[7],
                "line": int(r[9]),
                "end": int(r[10]),
                "ccn": int(r[1]),
                "nloc": int(r[0]),
                "params": int(r[3]),
            }
        )
    return found


def keyed(functions: list[dict]) -> dict[str, dict]:
    """Each function under its name; the second of a name is name#2, in the order of the file."""
    out, seen = {}, {}
    for f in sorted(functions, key=lambda f: f["line"]):
        seen[f["name"]] = seen.get(f["name"], 0) + 1
        out[f["name"] if seen[f["name"]] == 1 else f"{f['name']}#{seen[f['name']]}"] = f
    return out


def _cognitive(rel: str, text: str) -> dict[int, int]:
    """Each Python function's cognitive complexity by its first line; nothing for other languages or broken code."""
    if not rel.endswith(".py"):
        return {}
    try:
        return {f["line"]: f["cognitive"] for f in cognitive.functions(text)}
    except SyntaxError:
        return {}


def _with_cognitive(rel: str, text: str, functions: list[dict]) -> list[dict]:
    """The functions with their cognitive complexity (Python) and their own text, to tell a touched one."""
    lines, scores = text.splitlines(), _cognitive(rel, text)
    return [
        {
            **f,
            **({"cognitive": scores[f["line"]]} if f["line"] in scores else {}),
            "body": lines[f["line"] - 1 : f["end"]],
        }
        for f in functions
    ]


def over_limits(rel: str, text: str, held: dict, lizard=None) -> list[str]:
    """E11-F4-03: each function in this file over the limits, worst first: "rel::name is cyclomatic complexity 21
    (limit 15)"."""
    rows = (lizard or run_lizard)({rel: text}).get(rel, [])
    functions = keyed(_with_cognitive(rel, text, rows))
    over = [(f["ccn"], name, _over(f, held)) for name, f in functions.items()]
    return [f"{rel}::{name} is {_said(what)}" for _, name, what in sorted(over, key=lambda x: -x[0]) if what]


def _over(f: dict, held: dict) -> list[tuple[str, int, int]]:
    return [(m, f[m], held[m].hard) for m in MEASURES if m in f and f[m] > held[m].hard]


def _said(over: list[tuple[str, int, int]]) -> str:
    return ", ".join(f"{MEASURES[m]} {v} (limit {limit})" for m, v, limit in over)


def _scores(f: dict) -> str:
    """Each score of a function, as it is: "cyclomatic complexity 7, lines 20, parameters 3"."""
    return ", ".join(f"{MEASURES[m]} {f[m]}" for m in MEASURES if m in f)


def _simpler(old: dict, new: dict) -> bool:
    shared = [m for m in MEASURES if m in old and m in new]
    better = any(new[m] < old[m] for m in shared if m in SIMPLER)
    return better and not any(new[m] > old[m] for m in shared)


def _legacy(name: str, old: dict, new: dict, rules: dict) -> str | None:
    held = rules["limits"]
    now = _over(new, held)
    if rules["on_touch"] == "strict" and now:
        return f"{name} was changed and is still {_said(now)}; on_touch is strict: a touched function must be within the limits."
    if _simpler(old, new):
        return None
    return (
        f"{name} was changed and is still {_said(now) if now else _scores(new)} (was {_scores(old)}). Touched it, so "
        "leave it simpler."
    )


def verdict(name: str, old: dict | None, new: dict, rules: dict) -> str | None:
    """What stops this function, or None. rules: the project's complexity (its limits and on_touch)."""
    held = rules["limits"]
    if old is None:
        return f"{name} is new and over the limit: {_said(_over(new, held))}." if _over(new, held) else None
    if old["body"] == new["body"]:
        return None  # untouched: the ratchet's
    if _over(old, held):
        return _legacy(name, old, new, rules)
    now = _over(new, held)
    return f"{name} was within the limits and now is not: {_said(now)}." if now else None


def gamed(name: str, before: dict, now: dict, side: tuple[str, str | None, str]) -> str | None:
    """E11-F2-04: a new function that only games the counter (lib/gaming.py), or None. side: the file (_sides)."""
    rel, _, text = side
    if name in before or now[name]["name"] == "(anonymous)":
        return None
    if gaming.meaningless(name, set(now)):
        return f"{rel}::{name} is new and its name says nothing: name it for what it does or gives back."
    fresh = {f["name"].rpartition(".")[2] for key, f in now.items() if key not in before}
    target = gaming.pass_through(text, now[name]["line"], fresh) if rel.endswith(".py") else None
    if target is None:
        return None
    return f"{rel}::{name} only hands its arguments on to {target}: fold it into {target} or give it a job of its own."


def judged(rel: str, conf: dict) -> bool:
    """A file the quality step measures: code, under its paths, no test and nothing vendored."""
    return quality_files.under(rel, conf) and quality_files.code_files([rel], conf) == [rel]


def _sides(changes, conf: dict) -> dict[str, tuple[str, str | None, str]]:
    """The changed files to judge: rel → (rel, its text before or None, its text now)."""
    out = {}
    for rel, old, new in changes:
        if new is None or old == new or not judged(rel, conf):
            continue
        out[rel] = (rel, None if old is None else old.decode(errors="replace"), new.decode(errors="replace"))
    return out


def _measured(sides: dict, lizard) -> dict[str, tuple[dict, dict]]:
    """rel → (its functions before, now), each keyed by name."""
    texts = {f"new/{rel}": new for rel, (_, _, new) in sides.items()}
    texts.update({f"old/{rel}": old for rel, (_, old, _) in sides.items() if old is not None})
    found = lizard({**texts, **canary.KNOTS})  # E11-F3-02: the planted knots in the same run
    blind = canary.missed(found) + canary.unproven()
    if blind:
        raise quality.QualityError("; ".join(blind))
    return {
        rel: (
            keyed(_with_cognitive(rel, old or "", found.get(f"old/{rel}", []))),
            keyed(_with_cognitive(rel, new, found.get(f"new/{rel}", []))),
        )
        for rel, (_, old, new) in sides.items()
    }


def check(root: Path, changes, lizard=None) -> list[str]:
    """What stops it: each changed function the limits refuse, then how to split; [] when all is well."""
    conf = project.load(root)
    sides = _sides(changes, (conf["audit"] or {}).get("quality") or {})
    if not sides:
        return []
    try:
        measured = _measured(sides, lizard or run_lizard)
    except quality.QualityError as e:
        return [f"the changed functions could not be measured: {e}", ADVICE]
    refused = [
        line
        for rel, (before, now) in measured.items()
        for name, f in now.items()
        for line in (
            verdict(f"{rel}::{name}", before.get(name), f, conf["complexity"]),
            gamed(name, before, now, sides[rel]),
        )
        if line
    ]
    return [*refused, ADVICE] if refused else []
