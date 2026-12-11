"""The gates are the product owner's (F-176): an agent never loosens the lint, the tests or the security scans itself.

What drives a gate (a lint or test configuration, an ignore or allow list of a scanner, an accepted risk, a baseline,
crissp's configuration, the CI workflow, the git hook, the agents' guard) may change only with the product owner's
approval, and so may a new suppression comment in any code or configuration file (noqa, nosec, eslint-disable,
@ts-ignore, pragma: no cover ...); a document (Markdown, text) or the backlog that names one in a sentence is prose,
never a suppression (F-198). A baseline may always get stricter (fewer findings, more coverage), never looser; so may
the deadlines in suites.json complexity.steps (E11-F6-02: a ceiling lowered, a date brought forward, a step added),
while a later date, a higher ceiling or any other change of suites.json is the product owner's.

    crissp approve <file>... --why "..."   records the approval of each file's content as it is now
                                           (crissp/testsuite/approvals.json: file, sha256, why, by, at, via), once the
                                           product owner chose Approve in the agent's own question tool (Claude Code,
                                           Vibe: lib/asked.py, F-187; the app writes that answer, never the model), or
                                           typed approve at a terminal (/dev/tty). An agent may run it: it then says the
                                           one question to ask. An approval holds for that content and reason only.
    crissp approve <file>... --why "..." --by "Name <email>" --via <platform> --answer <signed answer>
                                           the same yes, given on a platform the project trusts and signed there
                                           (F-203): lib/approvers.py checks it against the key approvers.json trusts
                                           for that platform as committed, then it is recorded
    baseline(root, token, before, trust)   crissp init --baseline: a new project's starting gates, signed by a platform
                                           the project trusts (--trust <via>=<key>), before its first commit
    check(root, changes)                   what stops a commit (the staged changes: lib/hook.py) or crissp check (every
                                           commit since the last green one: lib/check.py)

What it is and is not: it stops an agent that edits a gate and commits, with a message that says so (the hook, the
check and the full run, and the agents' guard at the edit itself). An agent with a shell can still write the approvals
file the way a person could; the backstop that no agent reaches is the review of the pull request (CODEOWNERS on these
files, branch protection). Standard library only.
"""

import datetime
import fnmatch
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import approvers  # F-203: the product owner's yes, signed by a platform the project trusts
import asked  # F-187: the product owner's yes in their agent's own question
import limits  # E11-F6-02: the deadlines of complexity.steps, and when they only got stricter
import signed  # F-203: a baseline a trusted platform signed (Ed25519, standard library)

APPROVALS = "crissp/testsuite/approvals.json"
APPROVERS = approvers.APPROVERS  # the keys of the platforms the project trusts: {"approvers": [{"via", "key"}]}
# (pattern, the gate it drives); fnmatch over the project path, "*" crosses folders
GATES = (
    ("pyproject.toml", "ruff, pytest and coverage settings"),
    ("*/pyproject.toml", "ruff, pytest and coverage settings"),
    ("*ruff.toml", "the Python lint (ruff)"),
    ("*.coveragerc", "the coverage of the tests"),
    ("*setup.cfg", "the Python lint and the tests"),
    ("*pytest.ini", "the tests (pytest)"),
    ("*tox.ini", "the tests"),
    ("*.flake8", "the Python lint"),
    ("*mypy.ini", "the type checks"),
    ("*eslint.config.*", "the JavaScript lint (ESLint)"),
    ("*.eslintrc*", "the JavaScript lint (ESLint)"),
    ("*.eslintignore", "the JavaScript lint (ESLint)"),
    ("*stylelint.config.*", "the CSS lint (stylelint)"),
    ("*.stylelintrc*", "the CSS lint (stylelint)"),
    ("*.stylelintignore", "the CSS lint (stylelint)"),
    ("*tsconfig*.json", "the TypeScript checks"),
    ("*vitest.config.*", "the frontend's tests"),
    ("*jest.config.*", "the frontend's tests"),
    ("*playwright.config.*", "the end-to-end tests"),
    ("*.semgrepignore", "the code scan (Semgrep)"),
    ("*.gitleaks.toml", "the secrets scan (gitleaks)"),
    ("*.gitleaksignore", "the secrets scan (gitleaks)"),
    ("*.trivyignore*", "the CVE and misconfiguration scan (trivy)"),
    ("crissp/testsuite/accepted-risks.json", "the CVE audit (accepted risks)"),
    ("crissp/testsuite/lint-exceptions.json", "the lint (its exceptions)"),
    ("crissp/testsuite/suites.json", "every step crissp runs"),
    (APPROVERS, "who may approve from another platform"),
    ("crissp/testsuite/zap/*", "the scan of the running app (ZAP rules)"),
    (".github/workflows/*", "the CI"),
    (".gitlab-ci.yml", "the CI"),
    (".githooks/*", "the lint before every commit"),
    (".claude/settings.json", "the agents' guard (Claude Code)"),
    (".github/CODEOWNERS", "who reviews the gates"),
    ("CODEOWNERS", "who reviews the gates"),
)
# baselines: tighter passes without an approval. "down": a number per entry that may only go down (findings,
# complexity); "up": one that may only go up (coverage); "grows": a list of parts that may only grow (clean parts)
BASELINES = {
    "crissp/testsuite/lint-baseline.json": "down",
    "crissp/testsuite/quality-baseline.json": "down",
    "crissp/testsuite/coverage-baseline.json": "up",
    "crissp/testsuite/clean-paths.json": "grows",  # E11-F2-02: a clean part stays clean
}
SUPPRESS = re.compile(
    r"#\s*noqa\b|#\s*nosec\b|\bnosemgrep\b|gitleaks:allow|#\s*type:\s*ignore|pragma:\s*no\s*(?:cover|branch)|"
    r"#\s*pylint:\s*disable|\beslint-disable|\bstylelint-disable|@ts-(?:ignore|expect-error|nocheck)|"
    r"\b(?:istanbul|c8|v8)\s+ignore\b|\bNOLINT\b|"
    r"\blizard\s+forgives?\b|/\*\s*eslint\s+[\w@/-]+\s*:",  # E11-F3-01: lizard's own, and ESLint's inline rule settings
    re.IGNORECASE,
)
# F-198: prose never suppresses a scan or drives a gate: a document or the backlog that names noqa or nosemgrep in a
# sentence (a decision against them) is no suppression; code and configuration stay held
DOCUMENTS = (".md", ".markdown", ".mdown", ".rst", ".adoc")
PROSE = (*DOCUMENTS, ".txt")
BACKLOG = "crissp/backlog/"


def prose(rel: str) -> bool:
    """A document, a text file or the backlog: a suppression named there is a sentence, never a suppression."""
    return rel.startswith(BACKLOG) or rel.lower().endswith(PROSE)


def document(rel: str) -> bool:
    """A document or the backlog: read by people only. A text file is not: it can configure a scan (a ZAP rules
    file, a requirements list), so it still drives its gate."""
    return rel.startswith(BACKLOG) or rel.lower().endswith(DOCUMENTS)


def gate_of(rel: str) -> str | None:
    """The gate a file drives, or None."""
    if document(rel):
        return None
    if rel in BASELINES:
        return "a baseline (it may only get stricter)"
    return next((gate for pattern, gate in GATES if fnmatch.fnmatchcase(rel, pattern)), None)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def approvals(root: Path) -> list[dict]:
    try:
        data = json.loads((Path(root) / APPROVALS).read_text())
    except (OSError, ValueError):
        return []
    items = data.get("approvals") if isinstance(data, dict) else None
    return [a for a in items if isinstance(a, dict)] if isinstance(items, list) else []


def approved(root: Path, rel: str, content: bytes | None) -> dict | None:
    """The approval that holds for this content of the file (None when the file is gone: a removal is approved by
    an approval of the file with no sha256)."""
    digest = sha(content) if content is not None else ""
    return next(
        (
            a
            for a in approvals(root)
            if a.get("file") == rel and str(a.get("sha256") or "") == digest and str(a.get("why") or "").strip()
        ),
        None,
    )


def numbers(data, path: str = "") -> dict[str, float]:
    """Every number in a JSON value, by its path (a baseline's entries)."""
    if isinstance(data, bool):
        return {}
    if isinstance(data, (int, float)):
        return {path: float(data)}
    if isinstance(data, dict):
        return {k: v for key, value in data.items() for k, v in numbers(value, f"{path}/{key}").items()}
    if isinstance(data, list):
        return {k: v for i, value in enumerate(data) for k, v in numbers(value, f"{path}/{i}").items()}
    return {}


def _no_new_reason(before: dict, after: dict) -> bool:
    return len(after.get("accepted") or []) <= len(before.get("accepted") or [])


def _down(before: dict, after: dict) -> bool:
    """No number went up and none appeared (a new entry is a new finding)."""
    was, now = numbers(before), numbers(after)
    return _no_new_reason(before, after) and all(k in was and v <= was[k] for k, v in now.items())


def _up(before: dict, after: dict) -> bool:
    """No number went down and none disappeared (a file's coverage left out)."""
    was, now = numbers(before), numbers(after)
    return _no_new_reason(before, after) and all(k in now and now[k] >= v for k, v in was.items())


def _grows(before: dict, after: dict) -> bool:
    """Every part that was clean still is: there itself, or under a wider part now."""
    now = after.get("clean")
    if not isinstance(now, list):
        return False
    return all(any(p == q or p.startswith(f"{q}/") for q in now) for p in before.get("clean") or [])


STRICTER = {"down": _down, "up": _up, "grows": _grows}
SUITES = "crissp/testsuite/suites.json"


def _complexity(conf: dict) -> dict | None:
    block = conf.get("complexity", {})
    return block if isinstance(block, dict) else None


def _without_steps(conf: dict, block: dict) -> dict:
    return {**conf, "complexity": {k: v for k, v in block.items() if k != "steps"}}


def _deadlines(before: dict, after: dict) -> bool:
    """suites.json (E11-F6-02): nothing changed but complexity.steps, and every step is still held by one as strict."""
    was, now = _complexity(before), _complexity(after)
    if was is None or now is None or _without_steps(before, was) != _without_steps(after, now):
        return False
    try:
        return limits.tightened(limits.steps(was.get("steps")), limits.steps(now.get("steps")))
    except limits.LimitsError:
        return False


# what may get stricter without an approval, and how that is judged: the baselines by their kind, and suites.json's
# deadlines
JUDGED = {**{rel: STRICTER[kind] for rel, kind in BASELINES.items()}, SUITES: _deadlines}


def stricter(rel: str, old: bytes | None, new: bytes | None) -> bool:
    """A baseline that only got stricter, by its kind (BASELINES), and no accepted reason added; or suites.json with
    only its deadlines brought down or forward."""
    judge = JUDGED.get(rel)
    if judge is None:
        return False
    try:
        before, after = json.loads(old or b"{}"), json.loads(new or b"null")
    except ValueError:
        return False
    both = isinstance(after, dict) and isinstance(before, dict)
    return both and judge(before, after)


def added_suppressions(old: bytes | None, new: bytes | None) -> list[str]:
    """The suppression comments the new content has more of than the old one (each kind counted)."""

    def count(data: bytes | None) -> dict[str, int]:
        found: dict[str, int] = {}
        for m in SUPPRESS.finditer((data or b"").decode(errors="replace")):
            kind = re.sub(r"\s+", " ", m.group(0).lower())
            found[kind] = found.get(kind, 0) + 1
        return found

    was, now = count(old), count(new)
    return sorted(k for k, n in now.items() if n > was.get(k, 0))


def _loosening(rel: str, new: bytes | None, gate: str | None, more: list[str]) -> str:
    """One loosening, in a line: the file, changed or removed, its gate and the suppressions it adds."""
    what = f"{rel} {'changed' if new is not None else 'removed'}" + (f" ({gate})" if gate else "")
    if more:
        what += f", new suppression{'s' * (len(more) > 1)}: {', '.join(more)}"
    return what


def loosened(root: Path, rel: str, old: bytes | None, new: bytes | None) -> str | None:
    """What one change (the file's content before and after; None: not there) loosens, in a line; None when it
    loosens nothing (unchanged, stricter, no gate and no new suppression) or the product owner approved it."""
    if old == new or stricter(rel, old, new):
        return None
    gate = gate_of(rel)
    more = added_suppressions(old, new) if new is not None and not prose(rel) else []
    if (gate is None and not more) or approved(root, rel, new):
        return None
    return _loosening(rel, new, gate, more)


def check(root: Path, changes: list[tuple[str, bytes | None, bytes | None]]) -> list[str]:
    """What stops it: each change (file, its content before, after; None: not there) that loosens a gate without the
    product owner's approval of that very content."""
    out = [what for rel, old, new in changes if (what := loosened(root, rel, old, new))]
    if not out:
        return []
    return [
        *out,
        "These loosen the gates, and the gates are the product owner's. An agent: undo it (fix the code instead of "
        "silencing it) or ask the product owner: run "
        f'`crissp approve {" ".join(o.split(" ")[0] for o in out)} --why "..."` (it says the one question to ask '
        "them), then commit again.",
    ]


# --- what changed: staged (the hook) or since a commit (crissp check) ---


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False)


def _blob(root: Path, spec: str) -> bytes | None:
    done = _git(root, "show", spec)
    return done.stdout if done.returncode == 0 else None


def staged(root: Path) -> list[tuple[str, bytes | None, bytes | None]]:
    """Every staged change: (file, in HEAD, staged)."""
    done = _git(root, "diff", "--cached", "--name-only", "-z", "--no-renames")
    names = [n for n in done.stdout.decode(errors="replace").split("\0") if n] if done.returncode == 0 else []
    return [(n, _blob(root, f"HEAD:{n}"), _blob(root, f":{n}")) for n in names]


def since(root: Path, base: str) -> list[tuple[str, bytes | None, bytes | None]]:
    """Every file changed from a commit to HEAD: (file, then, now)."""
    done = _git(root, "diff", "--name-only", "-z", "--no-renames", f"{base}..HEAD")
    names = [n for n in done.stdout.decode(errors="replace").split("\0") if n] if done.returncode == 0 else []
    return [(n, _blob(root, f"{base}:{n}"), _blob(root, f"HEAD:{n}")) for n in names]


def working(root: Path) -> list[tuple[str, bytes | None, bytes | None]]:
    """E11-F4-05: every change not committed yet, untracked files too: (file, in HEAD, now)."""
    listed = (
        _git(root, "diff", "HEAD", "--name-only", "-z", "--no-renames"),
        _git(root, "ls-files", "--others", "--exclude-standard", "-z"),
    )
    names = [n for done in listed if done.returncode == 0 for n in done.stdout.decode(errors="replace").split("\0")]
    return [(n, _blob(root, f"HEAD:{n}"), _now(root / n)) for n in dict.fromkeys(names) if n]


def _now(path: Path) -> bytes | None:
    return path.read_bytes() if path.is_file() else None


# --- crissp's own writes: crissp init and crissp repair ---

SKIP = {".git", "node_modules", ".venv", "venv", "__pycache__"}


def gate_files(root: Path) -> dict[str, bytes]:
    """Every gate file the project has now, by its content: git's list (tracked and new, the ignored ones left out),
    else every file but the usual tool folders (a folder that has no git yet)."""
    root = Path(root)
    done = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if done.returncode == 0:
        names = [n for n in done.stdout.decode(errors="replace").split("\0") if n]
    else:
        names = []
        for folder, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP]
            names += [str(Path(folder, f).relative_to(root)) for f in files]
    return {n: (root / n).read_bytes() for n in names if gate_of(n) and (root / n).is_file()}


def vouch(root: Path, before: dict[str, bytes], by: str, now=None) -> list[str]:
    """F-176: what crissp itself writes needs no product owner. Each gate file crissp init or repair wrote is recorded
    as crissp's (approvals.json, by crissp), but only when what was there before was no unapproved loosening: not
    there, as committed, or approved. A loosening an agent made before running crissp stays the product owner's."""
    mine = [
        rel
        for rel, content in gate_files(root).items()
        if before.get(rel) != content
        and (rel not in before or before[rel] == _blob(Path(root), f"HEAD:{rel}") or approved(root, rel, before[rel]))
    ]
    if mine:
        record(root, [(rel, (Path(root) / rel).read_bytes()) for rel in mine], f"written by {by}", by, now=now)
    return mine


def record(root: Path, files: list[tuple[str, bytes | None]], why: str, by: str, *, now=None, keeps=None) -> list[dict]:
    """The approvals of these contents (None: the file's removal), one per file: the newest; `keeps` what each also
    keeps: via, where the product owner said yes (their terminal, Claude Code's or Vibe's question, a platform), and
    a baseline's signed token."""
    when = (now or datetime.datetime.now)()
    at = (when if when.tzinfo else when.astimezone()).isoformat(timespec="seconds")  # F-185: a given zone stays
    names = {rel for rel, _ in files}
    new = [
        {"file": rel, "sha256": sha(data) if data is not None else "", "why": why, "by": by, "at": at} | (keeps or {})
        for rel, data in files
    ]
    target = Path(root) / APPROVALS
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = [a for a in approvals(root) if a.get("file") not in names]
    target.write_text(json.dumps({"approvals": kept + new}, indent=1, ensure_ascii=False) + "\n")
    return new


# --- F-203: a new project's starting gates (crissp init --baseline), signed by a platform it trusts ---

BASELINE_KEYS = {"at", "baseline", "by", "files", "via"}
SHA256 = re.compile(r"[0-9a-f]{64}")


def trusted(root: Path) -> list[tuple[str, str]]:
    """(platform, key) for every platform approvers.json trusts, as it is now ([]: none, or not readable)."""
    try:
        data = (Path(root) / APPROVERS).read_bytes()
    except OSError:
        return []
    return approvers.entries(data)


def _baseline_trust(root: Path, trust: tuple[str, str] | None) -> tuple[list[tuple[str, str]], str]:
    """The (platform, key) pairs to check a baseline with: the one --trust gives (refused when approvers.json trusts
    another key for that platform), else every one approvers.json trusts; or ([], why not)."""
    have = trusted(root)
    if trust:
        via, key = trust
        theirs = [k for v, k in have if v == via]
        if theirs and key not in theirs:
            return [], f"another {via} key than the one this project trusts ({APPROVERS})"
        have = [trust]
    keys = [(via, key) for via, key in have if signed.key_bytes(key) is not None]
    if not keys:
        return [], f"no platform key to check the baseline with (--trust <via>=<key>, or {APPROVERS})"
    return keys, ""


def _baseline_payload(token: str, keys: list[tuple[str, str]], repository: str) -> tuple[dict | None, str]:
    """The payload when a trusted platform's key signed exactly a baseline of this repository, else (None, why)."""
    via, payload = next(((v, p) for v, k in keys if (p := signed.read(token, k)) is not None), ("", None))
    if payload is None:
        names = ", ".join(sorted({v for v, _ in keys}))
        return None, f"the baseline is not signed by the key this project trusts for {names} (unsigned, changed or " + (
            "another key)"
        )
    files, by = payload.get("files"), payload.get("by")
    try:
        at = datetime.datetime.fromisoformat(str(payload.get("at")))
    except ValueError:
        at = None
    if (
        set(payload) != BASELINE_KEYS
        or payload["via"] != via
        or not (isinstance(by, str) and by.strip())
        or at is None
        or not (isinstance(files, dict) and files)
    ):
        return None, f"this is not a baseline (at, baseline, by, files and via {via}, nothing else)"
    if payload["baseline"] != repository:
        return None, f"a baseline of {payload['baseline']}, not of {repository}"
    return payload, ""


def _not_signed(payload: dict, before: dict[str, bytes]) -> list[str]:
    """Each file of the baseline that is no gate file, or whose content now is not the one the platform signed."""
    return [
        f"{rel}: no gate file" if not gate_of(rel) else f"{rel}: not the content {payload['via']} signed"
        for rel, digest in sorted(payload["files"].items())
        if not gate_of(rel) or not SHA256.fullmatch(str(digest)) or rel not in before or sha(before[rel]) != digest
    ]


def _trust(root: Path, via: str, key: str) -> None:
    """approvers.json trusts this platform's key (added to what it trusts already)."""
    have = trusted(root)
    if (via, key) in have:
        return
    target = Path(root) / APPROVERS
    target.parent.mkdir(parents=True, exist_ok=True)
    entries = [{"via": v, "key": k} for v, k in [*have, (via, key)]]
    target.write_text(json.dumps({"approvers": entries}, indent=1) + "\n")


def baseline(root: Path, token: str, before: dict[str, bytes], trust: tuple[str, str] | None, *, out=sys.stdout) -> int:
    """crissp init --baseline: record a new project's gate files as its starting gates, when a platform the project
    trusts signed exactly these contents for the person who created the project (by), with its key in approvers.json
    or the one --trust <via>=<key> gave (which crissp then writes there). Only before the first commit: after it, a
    change to a gate is `crissp approve`. Refused (2, nothing written): unsigned, changed, another key, another
    repository, a file that is no gate or not the content signed."""
    root = Path(root)
    payload, why, keys = None, "this repository already has commits; a baseline is a new project's starting gates", []
    if _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode != 0:
        keys, why = _baseline_trust(root, trust)
        if keys:
            payload, why = _baseline_payload(token, keys, root.name)
        wrong = _not_signed(payload, before) if payload else []
        if wrong:
            payload, why = None, "; ".join(wrong)
    if payload is None:
        print(f"Not recorded: {why}.", file=out)
        return 2
    via = payload["via"]
    _trust(root, via, next(k for v, k in keys if v == via))
    why = f"the starting gates of {root.name}, signed by {via} for {payload['by']}"
    at = datetime.datetime.fromisoformat(payload["at"])
    files = [(rel, before[rel]) for rel in sorted(payload["files"])]
    keeps = {"via": f"{via} (signed baseline)", "signed": token.strip()}
    record(root, files, why, payload["by"], now=lambda: at, keeps=keeps)
    for rel, _ in files:
        print(f"baseline: {rel} ({why})", file=out)
    return 0


# --- crissp approve ---


def tty_yes(question: str, opener=open, err=sys.stderr, path="/dev/tty") -> bool:
    """The product owner's yes, read from the terminal itself: an agent's tool has none, so it cannot answer.
    A terminal cannot seek, so it is opened twice (write, read): "r+" in text mode raises UnsupportedOperation."""
    try:
        with opener(path, "w", encoding="utf-8") as out, opener(path, encoding="utf-8") as tty:
            out.write(question)
            out.flush()
            return tty.readline().strip() == "approve"
    except OSError as e:
        print(f"(no terminal: {type(e).__name__}: {e})", file=err)
        return False


def who(root: Path) -> str:
    done = subprocess.run(["git", "-C", str(root), "config", "user.name"], capture_output=True, text=True, check=False)
    return done.stdout.strip() or os.environ.get("USER", "") or "the product owner"


PLATFORM = ("by", "via", "answer")
USAGE = (
    'usage: crissp approve <file>... --why "why the gate may change" '
    '[--by "Name <email>" --via <platform> --answer <its signed answer>]'
)


def _project_files(root: Path, files: list[str], out) -> list[tuple[str, Path]] | None:
    rels = []
    for name in files:
        path = (Path(root) / name).resolve()
        try:
            rels.append((str(path.relative_to(Path(root).resolve())), path))
        except ValueError:
            print(f"{name} is not in this project", file=out)
            return None
    return rels


@dataclass(frozen=True)
class Yes:
    """Where the product owner's yes comes from: their agent's own question, else the terminal (ask), or a platform
    the project trusts (platform: by, via and its signed answer); now: the clock (tests set it)."""

    ask: Callable[[str], bool] = tty_yes
    platform: dict | None = None
    now: Callable | None = None


@dataclass(frozen=True)
class Request:
    """One crissp approve: the files (as given, and their content now), why, and where it says what happened."""

    root: Path
    rels: list[tuple[str, Path]]
    contents: list[tuple[str, bytes | None]]
    why: str
    out: TextIO

    def again(self) -> str:
        """The crissp approve command that asks for these files again."""
        return f"crissp approve {' '.join(shlex.quote(rel) for rel, _ in self.rels)} --why {shlex.quote(self.why)}"


ASK = Yes()  # the product owner's yes in their agent's own question, else at the terminal


def platform_yes(request: Request, yes: Yes) -> list[dict] | None:
    """F-203: the product owner's yes given on a platform the project trusts (lib/approvers.py): its signed answer is
    checked against approvers.json as committed and approved, then recorded like any approval (by the person, via the
    platform, at the time of their yes); None, with one sentence, when it approves nothing."""
    root, platform = request.root, yes.platform
    trust = approvers.committed(root)
    try:
        if trust is not None and not approved(root, APPROVERS, trust):
            raise approvers.RefusedError(
                f"{APPROVERS} as committed is not approved by the product owner: no approver is trusted yet."
            )
        current = (yes.now or (lambda: datetime.datetime.now(datetime.UTC)))()
        at = approvers.verify(
            trust,
            request.contents,
            request.why,
            platform["by"],
            platform["via"],
            platform["answer"],
            current.astimezone(),
        )
    except approvers.RefusedError as e:
        print(f"Not approved: {e}", file=request.out)
        return None
    return record(root, request.contents, request.why, platform["by"], now=lambda: at, keeps={"via": platform["via"]})


def _asked(request: Request, yes: Yes) -> list[dict] | None:
    """The yes in the agent's own question (F-187), else at the terminal: recorded, or None with the question."""
    asking = asked.question(request.contents, request.why)
    via = asked.answered(request.root, request.contents, request.why)
    if via is None and yes.ask(f"{asking}\nType approve: "):
        via = "terminal"
    if via is None:
        print(asked.how_to_ask(asking, request.again()), file=request.out)
        return None
    return record(request.root, request.contents, request.why, who(request.root), now=yes.now, keeps={"via": via})


def approve(root: Path, files: list[str], why: str, yes: Yes = ASK, *, out=sys.stdout) -> int:
    """Record the product owner's approval of each file's content as it is now: their "Approve" to the one question,
    asked in their agent's own app (Claude Code, Vibe: lib/asked.py, F-187), else typed at their terminal, or given on
    a platform the project trusts (platform: by, via and its signed answer: lib/approvers.py, F-203)."""
    platform = yes.platform
    if not files or not why.strip() or (platform is not None and not all(platform.get(k) for k in PLATFORM)):
        print(USAGE, file=out)
        return 2
    rels = _project_files(root, files, out)
    if rels is None:
        return 2
    contents = [(rel, p.read_bytes() if p.exists() else None) for rel, p in rels]
    request = Request(root, rels, contents, why.strip(), out)
    new = platform_yes(request, yes) if platform is not None else _asked(request, yes)
    if new is None:
        return 1
    for a in new:
        print(f"approved {a['file']} ({a['sha256'][:12] or 'removed'}) by {a['by']} ({a['via']}): {a['why']}", file=out)
    print(f"Commit {APPROVALS} with the change.", file=out)
    return 0


OPTIONS = ("--why", "--by", "--via", "--answer")


def main(argv: list[str], root: Path | None = None) -> int:
    """crissp approve <file>... --why "..." [--by "Name <email>" --via <platform> --answer <signed answer>]"""
    root = Path(root or os.environ.get("CRISSP_ROOT") or os.getcwd()).resolve()
    given, files, i = {}, [], 0
    while i < len(argv):
        if argv[i] in OPTIONS and i + 1 < len(argv):
            given[argv[i][2:]], i = argv[i + 1], i + 2
            continue
        files.append(argv[i])
        i += 1
    why = given.pop("why", "")
    return approve(root, files, why, yes=Yes(platform=given)) if given else approve(root, files, why)


if __name__ == "__main__":  # pragma: no cover - run by the crissp command (crissp approve); main() is tested
    sys.exit(main(sys.argv[1:]))
