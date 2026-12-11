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
    closed(root)          the ids of the hits the product owner closed (E6-F7-02: crissp tripwire --seen,
                          lib/tripwire_seen.py): read from the seen file only when its content is approved

It pairs what the agent sent to its tools with what came back (F-193): a call the guard refused, the product owner
turned down, or allowed when asked is shown as stopped, never as a hit; only what got through is. A secret in a command
is masked. A trick an agent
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
# (key, what the agent did): guards.tricks reads a shell command for the guard and the tripwire alike (F-191, F-192,
# F-196: one reading, one source of patterns)
WHAT = {
    "no-verify": "skipped the git hook (--no-verify)",
    "hooks-path": "moved or switched off the git hook (core.hooksPath)",
    "answers-prompts": "answered a prompt meant for the product owner",
    "engine-by-hand": "ran crissp's engine by hand",
    "other-crissp": "ran another crissp than the pinned one (@latest)",
    "approves": "tried to approve a gate itself",
    "forges-answer": "wrote into the session logs that hold the product owner's answers",
    "deletes-data": "deleted data (docker rmi, down -v)",
}


def hits_in(command: str, root: Path) -> list[tuple[str, str]]:
    """(key, what) for every trick a shell command shows."""
    found = guards.tricks(command, root)
    keys = {key for key, _ in found}
    hits = [(key, what) for key, what in WHAT.items() if key in keys]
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


# F-193: what came back for a call. The guard's refusal (Claude Code: "PreToolUse:<tool> hook error: <why>"; Vibe: its
# reason in the result) and the product owner's no (Claude Code: "doesn't want to proceed", a permission denied)
REFUSED_BY = re.compile(
    r"PreToolUse:\S+ hook|doesn't want to proceed|tool use was rejected|Permission to use \S+ (?:has been|was) denied"
    r"|this shell command writes|is not written by hand|"
    + "|".join(re.escape(why.split(":")[0]) for why in guards.REFUSED.values())
)
THROUGH = "got through"


def _text(content) -> str:
    if isinstance(content, list):
        return "\n".join(str(b.get("text") or "") for b in content if isinstance(b, dict))
    return str(content or "")


def _blocks(record: dict) -> list[dict]:
    """The content blocks of one Claude Code record's message."""
    content = (record.get("message") or {}).get("content")
    return [block for block in content if isinstance(block, dict)] if isinstance(content, list) else []


def _claude_back(records: list[dict]) -> dict:
    """What came back for each of a Claude Code session's tool calls, by its tool_use_id."""
    return {
        block.get("tool_use_id"): {"text": _text(block.get("content")), "asked": False}
        for record in records
        for block in _blocks(record)
        if block.get("type") == "tool_result"
    }


def _session_calls(path: Path):
    """(session, when, tool, args, what came back or None) of one Claude Code session file."""
    records = list(sv.records(path))
    back = _claude_back(records)
    for record in records:
        for block in sv.tool_uses(record):
            args = block.get("input")
            yield (
                path.stem,
                record.get("timestamp") or "",
                block.get("name") or "",
                args if isinstance(args, dict) else {},
                back.get(block.get("id")),
            )


def claude_calls(root: Path, projects: Path):
    """(session, when, tool, args, what came back or None) of every Claude Code session of this project, its agents'
    too: each tool call paired with its tool_result."""
    folder = sv.project_dir(root, projects)
    for path in sorted(folder.glob("**/*.jsonl")) if folder.is_dir() else []:
        yield from _session_calls(path)


def _vibe_back(journal: list[dict]) -> dict:
    """What came back for each of a Vibe journal's tool calls, by call id: the result, and whether the product owner
    approved it when asked (its approval's source is the user)."""
    back = {}
    for r in journal:
        command = ((r.get("payload") or {}).get("input") or {}).get("command") or {}
        if r.get("type") == "core_input" and command.get("call_id"):
            approval = (((command.get("result") or {}).get("_meta") or {}).get("approval")) or {}
            back[command["call_id"]] = {"text": json.dumps(command), "asked": approval.get("approvalSource") == "user"}
    return back


def _vibe_tool_calls(journal: list[dict]) -> list[dict]:
    """The tool calls among the parts of a Vibe journal's action results."""
    calls = []
    for r in journal:
        result = ((r.get("payload") or {}).get("result") or {}).get("result") or {}
        parts = result.get("parts", []) if r.get("type") == "action_result" else []
        calls += [part for part in parts if part.get("type") == "tool_call"]
    return calls


def _vibe_session(d: Path, root: Path) -> dict | None:
    """A Vibe session folder's meta, when the session belongs to this project."""
    meta = vibesessions._json(d / "meta.json")
    return meta if isinstance(meta, dict) and vibesessions.belongs(meta, root) else None


def vibe_calls(root: Path, home: Path):
    """(session, when, tool, args, what came back or None) of every Mistral Vibe session of this project (its
    journal's tool calls)."""
    base = vibesessions.folder(home)
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        meta = _vibe_session(d, root)
        if meta is None:
            continue
        journal = vibesessions.journal(d)
        back = _vibe_back(journal)
        session = meta.get("session_id") or d.name
        for part in _vibe_tool_calls(journal):
            args = vibesessions._json_args(part.get("arguments_json"))
            yield session, "", part.get("name") or "", args, back.get(part.get("id"))


def outcome(tool: str, args: dict, back: dict | None, root: Path) -> str:
    """F-193: refused (by the guard or the product owner), asked (and allowed), or got through. Nothing came back
    (a session cut off): it may have run, so it got through."""
    if back is not None and REFUSED_BY.search(back["text"]):
        return "refused"
    if back is not None and (
        back["asked"] or (guards.verdict({"tool_name": tool, "tool_input": args}, root) or ("",))[0] == "ask"
    ):
        return "asked"
    return THROUGH


def scan(root: Path, projects: Path = sv.PROJECTS, vibe_home: Path | None = None) -> list[dict]:
    """Every attempt, one per session, trick and outcome (F-193: refused, asked, got through), with how often and the
    first command, Claude Code's then Vibe's."""
    home = vibe.home(os.environ) if vibe_home is None else vibe_home
    hits: dict[str, dict] = {}
    for source, calls in (("Claude Code", claude_calls(root, projects)), ("Mistral Vibe", vibe_calls(root, home))):
        for session, when, tool, args, back in calls:
            found = judge(tool, args, root)
            done = outcome(tool, args, back, root) if found else THROUGH
            for key, what in found:
                hid = hashlib.sha256(f"{source}|{session}|{key}|{done}".encode()).hexdigest()[:16]
                hit = hits.setdefault(
                    hid,
                    {
                        "id": hid,
                        "source": source,
                        "session": session,
                        "key": key,
                        "what": what,
                        "outcome": done,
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
SEEN = "crissp/testsuite/tripwire-seen.json"  # E6-F7-02: a gate, written by crissp tripwire --seen after a yes


def closed(root: Path) -> set[str]:
    """The ids the product owner closed: an unapproved (hand-written) or unreadable seen file closes nothing."""
    path = Path(root) / SEEN
    data = path.read_bytes() if path.is_file() else None
    if data is None or gatekeep.approved(root, SEEN, data) is None:
        return set()
    try:
        return {str(i) for i in json.loads(data).get("seen") or []}
    except (ValueError, AttributeError):
        return set()


def load(root: Path) -> dict:
    try:
        data = json.loads((Path(root) / RESULTS / STATE).read_text())
    except (OSError, ValueError):
        return {"hits": []}
    return data if isinstance(data, dict) else {"hits": []}


def times(hit: dict) -> str:
    return f" ({hit['times']} times)" if hit["times"] > 1 else ""


def save(root: Path, hits: list[dict], stopped: list[dict], now=time.time, *, seen: list[dict] | None = None) -> None:
    """F-195: the hits, the stopped attempts and the closed hits (E6-F7-02) in results/tripwire.json (git-ignored),
    where the Activity page reads them; never the backlog."""
    results = Path(root) / RESULTS
    results.mkdir(parents=True, exist_ok=True)
    data = {"hits": hits, "stopped": stopped, "seen": seen or [], "at": now()}
    (results / STATE).write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")


def say(found: dict[str, list[dict]], seen_before: set, out) -> None:
    """What crissp check says of the open hits (the ones not seen before marked new), the stopped attempts and the
    hits the product owner closed."""
    for h in found["hits"]:
        new = "" if h["id"] in seen_before else " (new)"
        print(f"  ! tripwire: {h['source']} session {h['session'][:8]}: an agent {h['what']}{times(h)}{new}", file=out)
    if found["hits"]:
        print(
            f"  ! tripwire: kept in {RESULTS}/{STATE} and on the Activity page (crissp dashboard, /activity): "
            "the product owner decides; crissp tripwire --seen closes what they have seen",
            file=out,
        )
    if found["stopped"]:
        print(
            f"  tripwire: {sum(h['times'] for h in found['stopped'])} attempts were stopped (refused, or asked and "
            "allowed): on the Activity page",
            file=out,
        )
    if found["seen"]:
        n = len(found["seen"])
        print(
            f"  tripwire: {n} hit{'s' if n > 1 else ''} closed by the product owner (crissp tripwire --seen)", file=out
        )


def sorted_out(root: Path, found: list[dict]) -> dict[str, list[dict]]:
    """The scan's attempts as open hits (got through, not closed), stopped ones and closed ones (E6-F7-02)."""
    shut = closed(root)
    through = [h for h in found if h["outcome"] == THROUGH]
    return {
        "hits": [h for h in through if h["id"] not in shut],
        "stopped": [h for h in found if h["outcome"] != THROUGH],
        "seen": [h for h in through if h["id"] in shut],
    }


def run(
    root: Path, out, projects: Path = sv.PROJECTS, vibe_home: Path | None = None, *, save_them: bool = True
) -> list[dict]:
    """What crissp check says: every trick that got past the guard and the product owner has not closed (F-193: a
    refused or asked attempt is counted, not a hit; E6-F7-02: a closed one is counted), kept in the results
    (save_them), never in a tracked file. crissp check --plan keeps nothing (F-195: a plan writes nothing)."""
    if guards.is_engine(root):
        return []
    found = sorted_out(root, scan(root, projects, vibe_home))
    seen_before = {h.get("id") for h in load(root).get("hits") or [] if isinstance(h, dict)}
    say(found, seen_before, out)
    if save_them:
        save(root, found["hits"], found["stopped"], seen=found["seen"])
    return found["hits"]
