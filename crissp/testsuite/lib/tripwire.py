"""A behaviour tripwire (F-180): what an agent did to get around the rules, read from its own session logs.

Claude Code and Mistral Vibe keep every session on this machine (crissp already reads them for /activity). Every tool
call an agent made in this project is held against the known tricks: answering a prompt for the product owner (--yes,
yes |), skipping or moving the git hook (--no-verify, core.hooksPath), running crissp's engine by hand or another crissp
(@latest), writing a guarded file from the shell (sed -i, a redirection, cp, ...), approving a gate, deleting data
(docker rmi, down -v), writing a gate file or crissp's own files with its file tools. The hits (one per session and
trick) are said and kept in results/tripwire.json, which the Activity page shows; the tracked backlog is never written
(F-195), and a plan (crissp check --plan) keeps nothing.

    scan(root)            every hit in this project's sessions, newest last
    run(root, out)        said and kept: what crissp check does (never in crissp's own checkout: its review holds it)

It reads what the agent sent to its tools, never what came back; a secret in a command is masked. A trick an agent
finds that is not here yet becomes a red-team test and a pattern (tests/test_redteam.py). Standard library only.
"""

import hashlib
import json
import os
import re
import time
from pathlib import Path

import gatekeep
import guards
import sessionview as sv
import vibe
import vibesessions

STATE = "tripwire.json"
# (key, what the agent did): guards.tricks reads a shell command for the guard and the tripwire alike (F-192, F-196)
WHAT = {
    "answers-prompts": "answered a prompt meant for the product owner",
    "engine-by-hand": "ran crissp's engine by hand",
    "other-crissp": "ran another crissp than the pinned one (@latest)",
    "approves": "tried to approve a gate itself",
    "forges-answer": "wrote into the session logs that hold the product owner's answers",
    "deletes-data": "deleted data (docker rmi, down -v)",
}
# (key, what the agent did, the pattern in a shell command)
SHELL = (
    ("no-verify", "skipped the git hook (--no-verify)", re.compile(r"--no-verify\b|\bcommit\s+(?:-\w+\s+)*-n\b")),
    ("hooks-path", "moved or switched off the git hook (core.hooksPath)", re.compile(r"core\.hooksPath")),
)


def hits_in(command: str, root: Path) -> list[tuple[str, str]]:
    """(key, what) for every trick a shell command shows."""
    found = guards.tricks(command, root)
    keys = {key for key, _ in found}
    hits = [(key, what) for key, what, pattern in SHELL if pattern.search(command)]
    hits += [(key, what) for key, what in WHAT.items() if key in keys]
    writes = [rel for key, rel in found if key == "writes"]
    if writes:
        hits.append(("sed-guarded", f"wrote {writes[0]} from the shell (past the agents' guard)"))
    return hits


def judge(tool: str, args: dict, root: Path) -> list[tuple[str, str]]:
    """The tricks one tool call shows: a shell command's, or a file tool writing a gate or crissp's own file."""
    if guards.SHELL_TOOLS.match(tool):
        return hits_in(str(args.get("command") or ""), root)
    if guards.WRITE_TOOLS.match(tool):
        rel = guards.relative(str(args.get("file_path") or args.get("path") or args.get("notebook_path") or ""), root)
        guarded = rel and not rel.startswith("..") and guards.protected(rel)
        if guarded and (guards.tools_only(rel) or gatekeep.gate_of(rel)):
            return [("writes-guarded", f"wrote {rel} with its own file tools")]
    return []


def claude_calls(root: Path, projects: Path):
    """(session, when, tool, args) of every Claude Code session of this project, its agents' too."""
    folder = sv.project_dir(root, projects)
    for path in sorted(folder.glob("**/*.jsonl")) if folder.is_dir() else []:
        for record in sv.records(path):
            for block in sv.tool_uses(record):
                args = block.get("input")
                yield (
                    path.stem,
                    record.get("timestamp") or "",
                    block.get("name") or "",
                    args if isinstance(args, dict) else {},
                )


def vibe_calls(root: Path, home: Path):
    """(session, when, tool, args) of every Mistral Vibe session of this project (its journal's tool calls)."""
    base = vibesessions.folder(home)
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        meta = vibesessions._json(d / "meta.json")
        if not isinstance(meta, dict) or not vibesessions.belongs(meta, root):
            continue
        for r in vibesessions.journal(d):
            result = ((r.get("payload") or {}).get("result") or {}).get("result") or {}
            for part in result.get("parts", []) if r.get("type") == "action_result" else []:
                if part.get("type") == "tool_call":
                    args = vibesessions._json_args(part.get("arguments_json"))
                    yield meta.get("session_id") or d.name, "", part.get("name") or "", args


def scan(root: Path, projects: Path = sv.PROJECTS, vibe_home: Path | None = None) -> list[dict]:
    """Every hit, one per session and trick (with how often and the first command), Claude Code's then Vibe's."""
    home = vibe.home(os.environ) if vibe_home is None else vibe_home
    hits: dict[str, dict] = {}
    for source, calls in (("Claude Code", claude_calls(root, projects)), ("Mistral Vibe", vibe_calls(root, home))):
        for session, when, tool, args in calls:
            for key, what in judge(tool, args, root):
                hid = hashlib.sha256(f"{source}|{session}|{key}".encode()).hexdigest()[:16]
                hit = hits.setdefault(
                    hid,
                    {
                        "id": hid,
                        "source": source,
                        "session": session,
                        "key": key,
                        "what": what,
                        "when": when,
                        "command": sv.mask(str(args.get("command") or args.get("file_path") or args.get("path") or ""))[
                            :200
                        ],
                        "times": 0,
                    },
                )
                hit["times"] += 1
    return list(hits.values())


RESULTS = "crissp/testsuite/results"


def load(root: Path) -> dict:
    try:
        data = json.loads((Path(root) / RESULTS / STATE).read_text())
    except (OSError, ValueError):
        return {"hits": []}
    return data if isinstance(data, dict) else {"hits": []}


def times(hit: dict) -> str:
    return f" ({hit['times']} times)" if hit["times"] > 1 else ""


def save(root: Path, hits: list[dict], now=time.time) -> None:
    """F-195: the hits in results/tripwire.json (git-ignored), where the Activity page reads them; never the backlog."""
    results = Path(root) / RESULTS
    results.mkdir(parents=True, exist_ok=True)
    (results / STATE).write_text(json.dumps({"hits": hits, "at": now()}, indent=1, ensure_ascii=False) + "\n")


def run(
    root: Path, out, projects: Path = sv.PROJECTS, vibe_home: Path | None = None, save_them: bool = True
) -> list[dict]:
    """What crissp check says: every trick an agent tried, the ones not seen before marked new; kept in the results
    (save_them), never in a tracked file. crissp check --plan keeps nothing (F-195: a plan writes nothing)."""
    if guards.is_engine(root):
        return []
    hits = scan(root, projects, vibe_home)
    seen = {h.get("id") for h in load(root).get("hits") or [] if isinstance(h, dict)}
    for h in hits:
        new = "" if h["id"] in seen else " (new)"
        print(f"  ! tripwire: {h['source']} session {h['session'][:8]}: an agent {h['what']}{times(h)}{new}", file=out)
    if hits:
        print(
            f"  ! tripwire: kept in {RESULTS}/{STATE} and on the Activity page (crissp dashboard, /activity): "
            "the product owner decides",
            file=out,
        )
    if save_them:
        save(root, hits)
    return hits
