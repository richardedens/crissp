"""The lint ratchet (F-152): a project that already has code switches its lint on, and the findings only go down.

    crissp/testsuite/lint-baseline.json     committed, like coverage-baseline.json: per lint folder (app/frontend), per
                                            file its sha256 and how many findings of each rule it had

    python3 crissp/testsuite/lib/frontend_lint.py --baseline [<folder>]
                                            write the folder's baseline from what the lint finds now: once, to switch the
                                            lint on; a folder that has one already is refused (it only shrinks)

Rules, once a folder has a baseline:
- A file the baseline names, unchanged (the same sha256), may keep up to its count of each rule; one more is red.
- A new file, or a changed one, has no findings at all: what is written or touched now is clean.
- A green run that finds fewer shrinks the baseline (a file with none left, or gone, leaves it). It never grows.
- A run of some files only (the pre-commit hook: the staged ones) judges those and leaves the baseline as it is.
Without a baseline every finding is red, as before. A Python folder's entry is lib/ruff_hold.py's instead ("functions":
ruff's findings per function and rule, E11-F1-02), so a one-line fix in a file with old knots does not block.

A rule can be switched off for the project, with a reason (F-153): crissp/testsuite/lint-exceptions.json,
{"exceptions": [{"rule", "why", "by", "since"}]}, like accepted-risks.json. Its findings are not counted, every run
says how many there were, and the dashboard lists the rules that are off. An incomplete entry is red and switches
nothing off.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline_limits  # E12-F1-06: the limits a baseline was taken at
import gatekeep  # F-176: an exception holds only as the product owner approved it
import guards

BASELINE = "crissp/testsuite/lint-baseline.json"
COMMENT = (
    "The lint ratchet (lib/lint_ratchet.py): per lint folder, per file its sha256 and its findings per rule. "
    "Findings only go down: a changed or new file is clean. Written by frontend_lint.py --baseline, shrunk by green runs."
)


def root_of(folder: Path, env: dict) -> Path:
    """The project: CRISSP_ROOT (a run and the hook set it), else the folder's git repository, else the folder."""
    if env.get("CRISSP_ROOT"):
        return Path(env["CRISSP_ROOT"]).resolve()
    done = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"], cwd=folder, capture_output=True, text=True, check=False
    )
    return Path(done.stdout.strip()).resolve() if done.returncode == 0 else folder.resolve()


def key_of(folder: Path, root: Path) -> str:
    """The folder's name in the baseline: its path in the project."""
    try:
        return folder.resolve().relative_to(root).as_posix() or "."
    except ValueError:
        return folder.resolve().as_posix()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def load(root: Path) -> dict:
    path = root / BASELINE
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("folders", {}) if isinstance(data, dict) else {}


def save(root: Path, folders: dict) -> None:
    path = root / BASELINE
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"$comment": COMMENT, "folders": {k: folders[k] for k in sorted(folders)}}
    path.write_text(json.dumps(body, indent=1, sort_keys=False) + "\n", encoding="utf-8")


def part(folders: dict, key: str, name: str) -> dict | None:
    """One part of a folder's baseline ("files": this ratchet's, "functions": ruff_hold's), or None: not there yet."""
    entry = folders.get(key) or {}
    return entry.get(name) if name in entry else None


def put(root: Path, key: str, name: str, value: dict | None) -> None:
    """Write one part of a folder's baseline (None: take it out), the other part as it is; an empty folder leaves."""
    folders = load(root)
    entry = {k: v for k, v in (folders.get(key) or {}).items() if k != name}
    entry |= {} if value is None else {name: value}
    folders = {k: v for k, v in folders.items() if k != key} | ({key: entry} if entry else {})
    save(root, folders)


def recorded_limits(folders: dict, key: str, name: str) -> dict | None:
    """E12-F1-06: the limits a folder's part was taken at; None: no record (the limits before E12-F1-04)."""
    return (part(folders, key, "limits") or {}).get(name)


def limits_untaken(folders: dict, key: str, name: str, hard: dict[str, int]) -> bool:
    """E12-F1-06: the folder's part was taken at looser limits than these (a part not there yet is written whole)."""
    if part(folders, key, name) is None:
        return False
    return bool(baseline_limits.tightened(hard, baseline_limits.recorded(recorded_limits(folders, key, name))))


def record_limits(root: Path, key: str, name: str, hard: dict[str, int] | None) -> None:
    """E12-F1-06: record the limits a folder's part holds at now (None: take its record out), the other part's record
    as it is."""
    held = {k: v for k, v in (part(load(root), key, "limits") or {}).items() if k != name}
    put(root, key, "limits", (held | {name: hard} if hard else held) or None)


def counts(findings: list[dict]) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for f in findings:
        rules = out.setdefault(f["file"], {})
        rules[f["rule"]] = rules.get(f["rule"], 0) + 1
    return out


def baseline_of(folder: Path, findings: list[dict]) -> dict:
    """A folder's baseline from what was found now."""
    return {
        "files": {
            file: {"sha256": digest(folder / file), "rules": dict(sorted(rules.items()))}
            for file, rules in sorted(counts(findings).items())
        }
    }


def _file(folder: Path, file: str, mine: list[dict], rules: dict[str, int], *, was: dict | None):
    """One file's findings against its baseline entry: what blocks, how many are allowed, its shrunk entry or None."""
    if was is None or was.get("sha256") != digest(folder / file):
        why = "a new file is clean" if was is None else "a changed file is clean"
        return [{**f, "why": why} for f in mine], 0, None
    limits = was.get("rules", {})
    blocking, allowed = [], 0
    for rule, n in rules.items():
        if n > limits.get(rule, 0):
            why = f"{n} of {rule}, the baseline allows {limits.get(rule, 0)}"
            blocking += [{**f, "why": why} for f in mine if f["rule"] == rule]
        else:
            allowed += n
    shrunk = {rule: n for rule, n in sorted(rules.items()) if n <= limits.get(rule, 0)}
    return blocking, allowed, ({"sha256": was["sha256"], "rules": shrunk} if shrunk else None)


def judge(
    folder: Path, findings: list[dict], known: dict | None, complete: bool
) -> tuple[list[dict], int, dict | None]:
    """What blocks, how many findings the baseline still allows, and the shrunk baseline (None: leave it as it is).

    Each blocking finding gets `why`. complete: every file of the folder was linted (not only the staged ones)."""
    files = (known or {}).get("files")
    if files is None:
        return [{**f, "why": ""} for f in findings], 0, None
    blocking, allowed, kept = [], 0, {}
    for file, rules in counts(findings).items():
        mine = [f for f in findings if f["file"] == file]
        more, ok, entry = _file(folder, file, mine, rules, was=files.get(file))
        blocking += more
        allowed += ok
        if entry:
            kept[file] = entry
    if blocking or not complete:
        return blocking, allowed, None
    tighter = {"files": dict(sorted(kept.items()))}
    return [], allowed, (tighter if tighter["files"] != files else None)


# E11-F1-06 (F-207, D-06): an old knot never blocks a fix elsewhere in its file
CLEAN = "crissp/testsuite/clean-paths.json"  # the parts with nothing over the limits (lib/quality.py writes it)
# the limits lib/touch.py judges per function in the commit hook (and the quality ratchet over the whole code)
PER_FUNCTION = frozenset(
    {
        "complexity",
        "sonarjs/cognitive-complexity",
        "max-lines-per-function",
        "max-params",
        "@typescript-eslint/max-params",
    }
)
# the rules crissp brought with readable code (E11): a baseline from before them takes their findings in once
TAKEN_IN = frozenset(
    {
        "max-depth",
        "max-lines",
        "max-statements",
        "max-nested-callbacks",
        "no-nested-ternary",
        "no-else-return",
        "react/jsx-max-depth",
        "react/no-multi-comp",
        "max-nesting-depth",
        "selector-max-compound-selectors",
        "selector-max-id",
        "selector-max-specificity",
    }
)


def clean_parts(root: Path) -> list[str]:
    path = root / CLEAN
    return json.loads(path.read_text(encoding="utf-8")).get("clean", []) if path.is_file() else []


def per_function(root: Path, folder: Path, findings: list[dict]) -> tuple[list[dict], int]:
    """The findings this ratchet judges, and how many of the limits per function it leaves to lib/touch.py: those
    outside a clean part (inside one they count like any rule)."""
    clean = clean_parts(root)

    def judged_here(f: dict) -> bool:
        where = key_of(folder / f["file"], root)
        return f["rule"] not in PER_FUNCTION or any(where == c or where.startswith(f"{c}/") for c in clean)

    kept = [f for f in findings if judged_here(f)]
    return kept, len(findings) - len(kept)


def untaken(folders: dict, key: str) -> list[str]:
    """The rules crissp brings that the folder's baseline was written before ([] without a baseline: it is written
    whole)."""
    if part(folders, key, "files") is None:
        return []
    return sorted(TAKEN_IN - set(part(folders, key, "rules") or []))


def take_in(folder: Path, findings: list[dict], files: dict) -> dict:
    """The files part with these findings added, for each file as it is now; a file changed since its entry is
    left as it is (a changed file is clean)."""
    out = dict(files)
    for file, rules in counts(findings).items():
        was, sha = files.get(file), digest(folder / file)
        if was is not None and was.get("sha256") != sha:
            continue
        held = dict((was or {}).get("rules", {}))
        held |= {rule: max(held.get(rule, 0), n) for rule, n in rules.items()}  # as it is now
        out[file] = {"sha256": sha, "rules": dict(sorted(held.items()))}
    return dict(sorted(out.items()))


# F-153: a rule switched off for this project, with why, by whom and since when (like accepted-risks.json)
EXCEPTIONS = "crissp/testsuite/lint-exceptions.json"
NEEDED = ("rule", "why", "by", "since")
OPTIONAL = ("file", "match")  # F-176: a ruff rule off in these files only (a glob); the line coverage leaves out
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def exceptions(root: Path) -> tuple[list[dict], list[str]]:
    """The project's rules switched off, and what is wrong in the file. An incomplete entry switches nothing off."""
    path = root / EXCEPTIONS
    if not path.is_file():
        return [], []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        return [], [f"{EXCEPTIONS} is not JSON: {e}"]
    entries = data.get("exceptions") if isinstance(data, dict) else None
    if not isinstance(entries, list):
        return [], [f'{EXCEPTIONS}: the rules switched off go in a list, "exceptions"']
    if entries and not guards.is_engine(root) and not gatekeep.approved(root, EXCEPTIONS, path.read_bytes()):
        return [], [
            f"{EXCEPTIONS} is not approved as it is now: it switches nothing off until the product owner runs "
            f'`crissp approve {EXCEPTIONS} --why "..."`'
        ]
    out, problems = [], []
    for n, entry in enumerate(entries, 1):
        entry = entry if isinstance(entry, dict) else {}
        why = entry_problem(n, entry)
        if why:
            problems.append(why)
        else:
            out.append(
                {k: entry[k].strip() for k in NEEDED}
                | {k: entry[k].strip() for k in OPTIONAL if isinstance(entry.get(k), str) and entry[k].strip()}
            )
    return out, problems


def entry_problem(n: int, entry: dict) -> str | None:
    """Why exception n switches nothing off, or None."""
    missing = [k for k in NEEDED if not isinstance(entry.get(k), str) or not entry[k].strip()]
    if missing:
        return f"{EXCEPTIONS}: exception {n} lacks {', '.join(missing)}, so it switches nothing off"
    if not DATE.fullmatch(entry["since"].strip()):
        return f"{EXCEPTIONS}: exception {n} ({entry['rule']}): since is a date, YYYY-MM-DD"
    return None


def without(findings: list[dict], off: list[dict]) -> tuple[list[dict], dict[str, int]]:
    """The findings of the rules that are on, and how many each rule that is off had."""
    rules = {e["rule"] for e in off}
    dropped: dict[str, int] = {}
    for f in findings:
        if f["rule"] in rules:
            dropped[f["rule"]] = dropped.get(f["rule"], 0) + 1
    return [f for f in findings if f["rule"] not in rules], dropped


# F-176: suppression comments do nothing (ruff --ignore-noqa, ESLint --no-inline-config, stylelint --ignore-disables,
# coverage without its pragma); what is off, is off here, approved by the product owner
RUFF_CODE = re.compile(r"[A-Z]+[0-9]+")
NO_COVER = "no cover"


def ruff_args(root: Path) -> list[str]:
    """The approved exceptions that are ruff rules, as ruff's own options: off in the files of file (a glob), else
    everywhere."""
    off, _ = exceptions(root)
    return [
        arg
        for e in off
        if RUFF_CODE.fullmatch(e["rule"])
        for arg in ("--extend-per-file-ignores", f"{e.get('file', '**')}:{e['rule']}")
    ]


def coverage_excludes(root: Path) -> list[str]:
    """The approved lines coverage leaves out (rule "no cover", match: a regular expression of the line)."""
    off, _ = exceptions(root)
    return [e["match"] for e in off if e["rule"] == NO_COVER and "match" in e]


def main(argv: list[str], env: dict) -> int:  # lib/steps.sh: ruff_check and covered
    root = Path(env.get("CRISSP_ROOT") or os.getcwd()).resolve()
    if argv == ["ruff-args"]:
        lines = ruff_args(root)
    elif argv == ["coverage-excludes"]:
        lines = coverage_excludes(root)
    else:
        print("usage: lint_ratchet.py ruff-args | coverage-excludes")
        return 2
    for line in lines:
        print(line)
    return 0


if __name__ == "__main__":  # pragma: no cover — run by lib/steps.sh (ruff_check, covered); main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
