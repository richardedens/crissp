"""What the orchestrator and its agents do now (E3-F3-01): the Activity page's data (/dashboard/activity.json).

From Claude Code's transcripts of this repository (~/.claude/projects/<repository path>/, read the way the session pages
read them, lib/sessionview.py), the sessions written in the last half hour, newest first. Per session:

- its title and the last prompt;
- the orchestrator (the main thread): its latest step (the tool, and the path, the command's description or the command
  itself, masked) and since when; busy while the session wrote something in the last two minutes;
- the history its last request carried (as the sessions report measures it, measure.history) and whether it is past
  300k tokens (measure.LONG): then it is time for a fresh session (E4-F1-02);
- every subagent it started: its type and description, running or finished (the subagent's own record says so; without
  one, a result means finished), and its own latest step and since when. Running agents first; agents that finished
  more than an hour ago are only counted ("earlier").

Only what Claude sent to its tools is shown, never what came back.

F-101: Mistral Vibe's sessions of this repository are listed beside them (lib/vibesessions.py, from VIBE_HOME, else
~/.vibe), in the same shape; each session says its source (claude or vibe).
"""

import json
import os
import time
from datetime import datetime
from pathlib import Path

import measure
import project
import sessionview as sv
import tripwire  # F-180: the tricks crissp check found in the sessions
import vibe
import vibesessions

WINDOW_S = 30 * 60  # a session written longer ago than this is not activity any more
QUIET_S = 120  # nothing written for this long: listed, no longer busy
FINISHED_S = 60 * 60  # a finished agent whose last step is older than this is counted, not listed
IMAGES, BIG_LINES, budget = measure.IMAGES, measure.BIG_LINES, measure.budget  # F-104: the context-budget checks


def _step(record: dict, block: dict, repo: sv.Repo) -> dict:
    if block.get("name") == "Agent":
        given = block.get("input") or {}
        return {
            "tool": "Agent",
            "kind": "agent",
            "text": f"started an agent: {given.get('description', '')}",
            "since": record.get("timestamp"),
        }
    act = sv.action(block, repo, record.get("cwd"))
    return {"tool": block.get("name", ""), "kind": act["kind"], "text": act["text"], "since": record.get("timestamp")}


def _latest(records: list[dict], repo: sv.Repo, skip: str | None = None) -> dict | None:
    for r in reversed(records):
        for b in reversed(sv.tool_uses(r)):
            if b.get("id") != skip:
                return _step(r, b, repo)
    return None


def _subagents(path: Path) -> dict[str, tuple[dict, Path]]:
    """The subagents' own records, by the id of the tool call that started each."""
    out = {}
    for meta in sorted((path.with_suffix("") / "subagents").glob("*.meta.json")):
        try:
            info = json.loads(meta.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        out[info.get("toolUseId", "")] = (info, meta.with_name(meta.name.removesuffix(".meta.json") + ".jsonl"))
    return out


def _last_prompt(main: list[dict]) -> str:
    """What the person last typed in the main thread (a task notification is none), masked and cut."""
    prompts = [p for r in main if (p := sv.prompt(r)) and not p.startswith("<task-notification>")]
    return sv.mask(prompts[-1][:300]) if prompts else ""


def _title(records: list[dict]) -> str:
    titles = [r["aiTitle"] for r in records if r.get("type") == "ai-title" and r.get("aiTitle")]
    return sv.mask(titles[-1]) if titles else ""


def _answered(main: list[dict]) -> set:
    """The ids of the tool calls that got a result in the main thread."""
    return {
        b.get("tool_use_id")
        for r in main
        for b in ((r.get("message") or {}).get("content") or [])
        if isinstance(b, dict) and b.get("type") == "tool_result"
    }


def _transcript(transcript: Path | None) -> tuple[list[dict], float]:
    """A subagent's own records and when it last wrote them (0: no transcript, or an empty one)."""
    mine = list(sv.records(transcript)) if transcript and transcript.is_file() else []
    return mine, (transcript.stat().st_mtime if mine else 0.0)


def _agent(record: dict, call: dict, found: tuple[dict, list[dict]], *, answered: set, repo: sv.Repo) -> dict:
    """One subagent as the page lists it: what it is, whether it runs, and its own latest step."""
    info, mine = found
    given = call.get("input") or {}
    idle = {"tool": "", "kind": "", "text": "", "since": record.get("timestamp")}
    running = not info["finished"] if "finished" in info else call.get("id") not in answered
    return {
        "name": info.get("description") or given.get("description", "agent"),
        "type": info.get("agentType") or given.get("subagent_type", "agent"),
        "running": running,
        **(_latest(mine, repo, skip=call.get("id")) or idle),
    }


def _agents(path: Path, main: list[dict], repo: sv.Repo) -> tuple[list[dict], float]:
    """Every subagent the main thread started, and when the last of their transcripts was written."""
    own, answered = _subagents(path), _answered(main)
    agents, written = [], 0.0
    for r in main:
        for call in (b for b in sv.tool_uses(r) if b.get("name") == "Agent"):
            info, transcript = own.get(call.get("id"), ({}, None))
            mine, when = _transcript(transcript)
            written = max(written, when)
            agents.append(_agent(r, call, (info, mine), answered=answered, repo=repo))
    return agents, written


def _long_finished(agent: dict, now: float) -> bool:
    """A finished agent whose last step is more than FINISHED_S ago: counted, not listed."""
    since = agent["since"]
    return not agent["running"] and bool(since) and now - datetime.fromisoformat(since).timestamp() > FINISHED_S


def _history(main: list[dict]) -> int:
    """The history the main thread's last measured request carried (measure.history); 0 before any."""
    sized = [r for r in main if r.get("type") == "assistant" and (r.get("message") or {}).get("usage")]
    return measure.history(sized[-1]) if sized else 0


def _whole_reads(main: list[dict], repo: sv.Repo, root: Path) -> list[str]:
    """The big files the main thread read whole (measure.whole), once per read."""
    reads = [b.get("input") or {} for r in main for b in sv.tool_uses(r) if b.get("name") == "Read"]
    return [w for given in reads if (w := measure.whole(repo.rel(given.get("file_path", "")), given, root))]


def _context(main: list[dict], repo: sv.Repo, root: Path) -> dict:
    """What the main thread's context carries: the last request's history, its images and big files read whole."""
    history, wholes = _history(main), _whole_reads(main, repo, root)
    pictures = sum(measure.images((r.get("message") or {}).get("content")) for r in main if r.get("type") == "user")
    return {
        "images": pictures,
        "whole": sorted(set(wholes)),
        "budget": budget(pictures, wholes),
        "history": history,
        "long": history > measure.LONG,
    }


def session(path: Path, root: Path, now: float) -> dict:
    repo = sv.Repo(root, sv.session_root(path))
    records = list(sv.records(path))
    main = [r for r in records if not r.get("isSidechain")]
    agents, written = _agents(path, main, repo)
    updated = max(path.stat().st_mtime, written)
    old = [a for a in agents if _long_finished(a, now)]
    return {
        **_context(main, repo, root),
        "id": path.stem,
        "source": "claude",
        "title": _title(records),
        "prompt": _last_prompt(main),
        "busy": now - updated < QUIET_S,
        "updated": updated,
        "main": _latest(main, repo),
        "agents": sorted((a for a in agents if a not in old), key=lambda a: not a["running"]),
        "earlier": len(old),
    }


def state(root: Path, projects: Path = sv.PROJECTS, now: float | None = None, vibe_home: Path | None = None) -> dict:
    """The sessions of this repository written in the last half hour, newest first, as the Activity page shows them:
    Claude Code's and Mistral Vibe's (F-101)."""
    now = time.time() if now is None else now
    folder = sv.project_dir(root, projects)
    recent = [p for p in folder.glob("*.jsonl") if now - p.stat().st_mtime <= WINDOW_S] if folder.is_dir() else []
    found = [session(p, root, now) for p in recent]
    found += vibesessions.sessions(root, vibe.home(os.environ) if vibe_home is None else vibe_home, now)
    try:
        conf = project.load(root)
    except project.ConfigError:
        conf = {"product": root.name, "monogram": root.name[:1].upper()}
    return {
        "sessions": sorted(found, key=lambda s: s["updated"], reverse=True),
        "now": now,
        "product": conf["product"],
        "monogram": conf["monogram"],
        "tripwire": tripwire.load(root).get("hits", [])[-20:],  # F-180: as crissp check last found them
        "tripwire_stopped": tripwire.load(root).get("stopped", [])[-20:],  # F-193: refused or asked, not hits
        "tripwire_seen": len(tripwire.load(root).get("seen") or []),  # E6-F7-02: closed by the product owner
    }
