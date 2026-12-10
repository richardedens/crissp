"""The gates are the product owner's (F-176): an agent never loosens the lint, the tests or the security scans itself.

What drives a gate (a lint or test configuration, an ignore or allow list of a scanner, an accepted risk, a baseline,
crissp's configuration, the CI workflow, the git hook, the agents' guard) may change only with the product owner's
approval, and so may a new suppression comment in any code or configuration file (noqa, nosec, eslint-disable,
@ts-ignore, pragma: no cover ...); a document (Markdown, text) or the backlog that names one in a sentence is prose,
never a suppression (F-198). A baseline may always get stricter (fewer findings, more coverage), never looser.

    crissp approve <file>... --why "..."   records the approval of each file's content as it is now
                                           (crissp/testsuite/approvals.json: file, sha256, why, by, at, via), once the
                                           product owner chose Approve in the agent's own question tool (Claude Code,
                                           Vibe: lib/asked.py, F-187; the app writes that answer, never the model), or
                                           typed approve at a terminal (/dev/tty). An agent may run it: it then says the
                                           one question to ask. An approval holds for that content and reason only.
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
from pathlib import Path

import asked  # F-187: the product owner's yes in their agent's own question

APPROVALS = "crissp/testsuite/approvals.json"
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
    ("crissp/testsuite/zap/*", "the scan of the running app (ZAP rules)"),
    (".github/workflows/*", "the CI"),
    (".gitlab-ci.yml", "the CI"),
    (".githooks/*", "the lint before every commit"),
    (".claude/settings.json", "the agents' guard (Claude Code)"),
    (".github/CODEOWNERS", "who reviews the gates"),
    ("CODEOWNERS", "who reviews the gates"),
)
# baselines: tighter passes without an approval. "down": a number per entry that may only go down (findings,
# complexity); "up": one that may only go up (coverage)
BASELINES = {
    "crissp/testsuite/lint-baseline.json": "down",
    "crissp/testsuite/quality-baseline.json": "down",
    "crissp/testsuite/coverage-baseline.json": "up",
}
SUPPRESS = re.compile(
    r"#\s*noqa\b|#\s*nosec\b|\bnosemgrep\b|gitleaks:allow|#\s*type:\s*ignore|pragma:\s*no\s*(?:cover|branch)|"
    r"#\s*pylint:\s*disable|\beslint-disable|\bstylelint-disable|@ts-(?:ignore|expect-error|nocheck)|"
    r"\b(?:istanbul|c8|v8)\s+ignore\b|\bNOLINT\b",
    re.IGNORECASE,
)
# F-198: prose never suppresses a scan or drives a gate: a document or the backlog that names noqa or nosemgrep in a
# sentence (a decision against them) is no suppression; code and configuration stay held
PROSE = (".md", ".markdown", ".mdown", ".rst", ".adoc", ".txt")
BACKLOG = "crissp/backlog/"


def prose(rel: str) -> bool:
    """A document or the backlog: read by people, never by a lint, a test or a scan."""
    return rel.startswith(BACKLOG) or rel.lower().endswith(PROSE)


def gate_of(rel: str) -> str | None:
    """The gate a file drives, or None."""
    if prose(rel):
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


def stricter(rel: str, old: bytes | None, new: bytes | None) -> bool:
    """A baseline that only got stricter: no number moved the wrong way, none appeared ("down": a new entry is a new
    finding) or disappeared ("up": a file's coverage left out), and no accepted reason was added."""
    try:
        before, after = json.loads(old or b"{}"), json.loads(new or b"null")
    except ValueError:
        return False
    if not isinstance(after, dict) or not isinstance(before, dict):
        return False
    if len(after.get("accepted") or []) > len(before.get("accepted") or []):
        return False
    was, now = numbers(before), numbers(after)
    if BASELINES[rel] == "down":
        return all(k in was and v <= was[k] for k, v in now.items())
    return all(k in now and now[k] >= v for k, v in was.items())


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


def check(root: Path, changes: list[tuple[str, bytes | None, bytes | None]]) -> list[str]:
    """What stops it: each change (file, its content before, after; None: not there) that loosens a gate without the
    product owner's approval of that very content."""
    out = []
    for rel, old, new in changes:
        if old == new:
            continue
        gate = gate_of(rel)
        if rel in BASELINES and stricter(rel, old, new):
            continue
        more = added_suppressions(old, new) if new is not None and not prose(rel) else []
        if (gate is None and not more) or approved(root, rel, new):
            continue
        what = f"{rel} {'changed' if new is not None else 'removed'}" + (f" ({gate})" if gate else "")
        if more:
            what += f", new suppression{'s' * (len(more) > 1)}: {', '.join(more)}"
        out.append(what)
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
        record(root, [(rel, (Path(root) / rel).read_bytes()) for rel in mine], f"written by {by}", by, now)
    return mine


def record(root: Path, files: list[tuple[str, bytes | None]], why: str, by: str, now=None, via=None) -> list[dict]:
    """The approvals of these contents (None: the file's removal), one per file: the newest; `via` says where the
    product owner said yes (their terminal, Claude Code's or Vibe's question)."""
    when = (now or datetime.datetime.now)()
    at = (when if when.tzinfo else when.astimezone()).isoformat(timespec="seconds")  # F-185: a given zone stays
    names = {rel for rel, _ in files}
    new = [
        {"file": rel, "sha256": sha(data) if data is not None else "", "why": why, "by": by, "at": at}
        | ({"via": via} if via else {})
        for rel, data in files
    ]
    target = Path(root) / APPROVALS
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = [a for a in approvals(root) if a.get("file") not in names]
    target.write_text(json.dumps({"approvals": kept + new}, indent=1, ensure_ascii=False) + "\n")
    return new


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


def approve(root: Path, files: list[str], why: str, ask=tty_yes, now=None, out=sys.stdout) -> int:
    """Record the product owner's approval of each file's content as it is now: their "Approve" to the one question,
    asked in their agent's own app (Claude Code, Vibe: lib/asked.py, F-187), else typed at their terminal."""
    if not files or not why.strip():
        print('usage: crissp approve <file>... --why "why the gate may change"', file=out)
        return 2
    rels = []
    for name in files:
        path = (Path(root) / name).resolve()
        try:
            rels.append((str(path.relative_to(Path(root).resolve())), path))
        except ValueError:
            print(f"{name} is not in this project", file=out)
            return 2
    why = why.strip()
    contents = [(rel, p.read_bytes() if p.exists() else None) for rel, p in rels]
    asking = asked.question(contents, why)
    via = asked.answered(root, contents, why)
    if via is None and ask(f"{asking}\nType approve: "):
        via = "terminal"
    if via is None:
        again = "crissp approve " + " ".join(shlex.quote(rel) for rel, _ in rels) + " --why " + shlex.quote(why)
        print(asked.how_to_ask(asking, again), file=out)
        return 1
    by = who(root)
    new = record(root, contents, why, by, now, via)
    for a in new:
        print(f"approved {a['file']} ({a['sha256'][:12] or 'removed'}) by {by} ({via}): {a['why']}", file=out)
    print(f"Commit {APPROVALS} with the change.", file=out)
    return 0


def main(argv: list[str], root: Path | None = None) -> int:  # crissp approve <file>... --why "..."
    root = Path(root or os.environ.get("CRISSP_ROOT") or os.getcwd()).resolve()
    why, files, i = "", [], 0
    while i < len(argv):
        if argv[i] == "--why" and i + 1 < len(argv):
            why, i = argv[i + 1], i + 2
            continue
        files.append(argv[i])
        i += 1
    return approve(root, files, why)


if __name__ == "__main__":  # pragma: no cover - run by the crissp command (crissp approve); main() is tested
    sys.exit(main(sys.argv[1:]))
