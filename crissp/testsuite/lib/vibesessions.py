"""What Mistral Vibe's sessions in this repository do now (F-101): the Activity page's second source, next to Claude
Code's transcripts (lib/activity.py).

Vibe keeps every session under VIBE_HOME (else ~/.vibe) in logs/session/unified/<session id>/: meta.json (its folder,
title, parent session, end time), a journal (journal/*.jsonl: what went into the model and what came back) and
context-breakdown.json (the size of its context now). This reads, for the sessions of this repository written in the
last half hour (a subagent is a session whose meta.json names its parent):

- the title and the last prompt;
- the main thread's latest step (Vibe's tool, the path or the command, masked) and since when; busy while the session
  wrote something in the last two minutes;
- the history its last request carried (the model's input tokens, else the context breakdown) and whether it is past
  300k tokens (measure.LONG): then it is time for a fresh session;
- its subagents, running until their meta.json has an end time, each with its own latest step;
- F-104: the images in its main context and the big files it read whole, said past measure's lines;
- F-109: the turns Vibe packed into generations/ and chunks/ (CURRENT names the generation, its checkpoint the
  chunks of messages and the context's tokens), read before the journal that follows them; a run_typescript call
  (how Vibe calls MCP tools) is shown by the tools it used.

Only what Vibe sent to its tools is shown, never what came back.
"""

import dataclasses
import json
import re
from datetime import UTC, datetime
from pathlib import Path

import measure
import sessionview as sv

WINDOW_S = 30 * 60  # as the Activity page: a session written longer ago than this is not activity any more
QUIET_S = 120
KIND = {
    "read_file": "read",
    "grep": "read",
    "glob": "read",
    "list_dir": "read",
    "search_tool_functions": "read",
    "write_file": "change",
    "edit": "change",
    "search_replace": "change",
    "bash": "run",
    "ask_user_question": "ask",
    "task": "agent",
}
CALLS = re.compile(r"\btools\.(\w+)\.(\w+)\(")  # F-109: a tool a run_typescript program calls


def folder(home: Path) -> Path:
    return home / "logs" / "session" / "unified"


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def journal(session: Path) -> list[dict]:
    return [r for p in sorted((session / "journal").glob("*.jsonl")) for r in sv.records(p)]


def updated(session: Path) -> float:
    return max(p.stat().st_mtime for p in (session / "meta.json", *(session / "journal").glob("*.jsonl")))


def belongs(meta: dict, root: Path) -> bool:
    """A session of this repository: its repository root or its working directory is the repository or inside it."""
    for where in (meta.get("repository_root"), (meta.get("environment") or {}).get("working_directory")):
        if where and (Path(where) == root or root in Path(where).parents):
            return True
    return False


def _place(name: str, args: dict, repo: sv.Repo) -> str:
    """A read or a change: the file it was about, relative to the repository; the tool's name without one."""
    where = args.get("path") or args.get("file_path")
    return (repo.rel(where) or where) if where else name


def _command(name: str, args: dict, repo: sv.Repo) -> str:
    """A run: its command's first line, masked and cut."""
    return sv.mask((args.get("command", "").splitlines() or [""])[0][:120])


def _started(name: str, args: dict, repo: sv.Repo) -> str:
    return f"started an agent: {args.get('description') or args.get('task', '')[:120]}"


def _tools_used(args: dict) -> str:
    """The tools a run_typescript program calls, per server ("" when it calls none)."""
    groups: dict[str, list[str]] = {}
    for space, tool in CALLS.findall(str(args.get("code", ""))):
        names = groups.setdefault(space.removeprefix("mcp_"), [])
        if tool not in names:
            names.append(tool)
    return "; ".join(f"{space}: {', '.join(names)}" for space, names in groups.items())


def _other(name: str, args: dict, repo: sv.Repo) -> str:
    """Any other tool: its name, or for a run_typescript program the tools it calls."""
    return (name == "run_typescript" and _tools_used(args)) or name


TEXT = {"read": _place, "change": _place, "run": _command, "agent": _started}  # what a step of each kind was about


def step(name: str, args: dict, repo: sv.Repo, since: str | None) -> dict:
    """One of Vibe's tool calls as the Activity page shows a step: its kind and what it was about."""
    kind = KIND.get(name, "other")
    text = TEXT.get(kind, _other)(name, args, repo)
    return {"tool": name, "kind": kind, "text": text, "since": since}


def _when(millis: int | None) -> str | None:
    return datetime.fromtimestamp(millis / 1000, UTC).isoformat() if millis else None


def packed(session: Path) -> tuple[list[dict], int]:
    """F-109: the messages of the turns Vibe packed (CURRENT → its generation's checkpoint → chunks), and the context's
    tokens it last reported; nothing when there is no pack or it cannot be read."""
    current = _json(session / "CURRENT")
    generation = current.get("generation") if isinstance(current, dict) else None
    if not isinstance(generation, str) or not generation.isdigit():
        return [], 0
    where = session / "generations" / generation
    manifest = _json(where / "manifest.json") or {}
    checkpoint = _json(where / "checkpoint.json") or {}
    messages = []
    for chunk in (manifest.get("checkpoint") or {}).get("chunks") or []:
        entries = _json(session / "chunks" / f"{chunk}.json") if re.fullmatch(r"\w+", str(chunk)) else None
        messages += [e["message"] for e in entries or [] if isinstance(e, dict) and isinstance(e.get("message"), dict)]
    return messages, int(checkpoint.get("last_reported_context_tokens") or 0)


@dataclasses.dataclass
class _Seen:
    """What one session's turns showed so far, in their order: its prompts, its tool calls (the name, the arguments and
    since when), the images it put into the model, the last request's history and the time of the last input."""

    prompts: list[str] = dataclasses.field(default_factory=list)
    calls: list[tuple[str, dict, str | None]] = dataclasses.field(default_factory=list)
    images: int = 0
    history: int = 0
    millis: int | None = None


def _text(parts: list[dict]) -> str:
    return " ".join(p.get("text", "") for p in parts if p.get("type") == "text")


def _packed_prompt(seen: _Seen, parts: list[dict]) -> None:
    seen.images += measure.images(parts)
    seen.prompts.append(_text(parts))


def _packed_calls(seen: _Seen, parts: list[dict]) -> None:
    """A packed answer's tool calls; a packed turn has no time."""
    for part in (p for p in parts if p.get("type") == "tool_call"):
        value = (part.get("arguments") or {}).get("value")
        seen.calls.append((part.get("name", ""), value if isinstance(value, dict) else {}, None))


PACKED = {"user": _packed_prompt, "assistant": _packed_calls}  # a packed message by its role; the others are results


def _input(seen: _Seen, payload: dict) -> None:
    """What went into the model: its images (F-104), its time, and the person's prompt."""
    given = payload.get("input") or {}
    seen.images += measure.images(given)
    seen.millis = (given.get("determinism") or {}).get("time_unix_ms") or seen.millis
    command = given.get("command") or {}
    if command.get("type") == "user_message":
        seen.prompts.append(_text(command.get("content", [])))


def _result(seen: _Seen, payload: dict) -> None:
    """What came back from the model: the history its request carried and the tools it called."""
    result = (payload.get("result") or {}).get("result") or {}
    seen.history = (result.get("usage") or {}).get("input_tokens", seen.history)
    since = _when(seen.millis)
    for part in (p for p in result.get("parts", []) if p.get("type") == "tool_call"):
        seen.calls.append((part.get("name", ""), _json_args(part.get("arguments_json")), since))


JOURNAL = {"core_input": _input, "action_result": _result}  # a journal record by its type; the others are not read


def _history(seen: _Seen, tokens: int, session: Path) -> int:
    """The last request's history: the journal's, else the pack's tokens, else the context breakdown."""
    if seen.history:
        return seen.history
    if tokens:
        return tokens
    breakdown = _json(session / "context-breakdown.json") or {}
    return sum(v for v in breakdown.values() if isinstance(v, int))


def _whole_reads(calls: list[tuple[str, dict, str | None]], repo: sv.Repo) -> list[str]:
    """The big files read whole (F-104), each once, in order."""
    reads = [args for name, args, _ in calls if name == "read_file"]
    return sorted({w for args in reads if (w := measure.whole(repo.rel(args.get("path", "")), args, repo.root))})


def _read_packed(seen: _Seen, messages: list[dict]) -> None:
    for m in messages:
        role = PACKED.get(m.get("role"))
        if role:
            role(seen, [p for p in m.get("content") or [] if isinstance(p, dict)])


def _read_journal(seen: _Seen, records: list[dict]) -> None:
    for r in records:
        kind = JOURNAL.get(r.get("type"))
        if kind:
            kind(seen, r.get("payload") or {})


def _latest(seen: _Seen, repo: sv.Repo) -> dict | None:
    """The last tool call as a step; None before any."""
    if not seen.calls:
        return None
    name, args, since = seen.calls[-1]
    return step(name, args, repo, since)


def read(session: Path, repo: sv.Repo) -> dict:
    """The prompts, the latest step and the last request's input tokens of one session: its packed turns, then its
    journal."""
    seen = _Seen()
    messages, tokens = packed(session)
    _read_packed(seen, messages)
    _read_journal(seen, journal(session))
    return {
        "prompts": seen.prompts,
        "main": _latest(seen, repo),
        "history": _history(seen, tokens, session),
        "images": seen.images,
        "whole": _whole_reads(seen.calls, repo),
    }


def _json_args(text: str | None) -> dict:
    try:
        given = json.loads(text or "{}")
    except ValueError:
        given = {}
    return given if isinstance(given, dict) else {}


def _metas(base: Path) -> dict[Path, dict]:
    """Every session folder with a meta.json that can be read, by its folder."""
    folders = sorted(base.iterdir()) if base.is_dir() else []
    return {d: m for d in folders if isinstance(m := _json(d / "meta.json"), dict)}


def _agents(parent: dict, metas: dict[Path, dict], repo: sv.Repo) -> list[dict]:
    """The subagents of a session (their meta.json names it as parent), running first, each with its latest step. A
    session without an id has none (F-208: else every session without a parent would match it)."""
    if not parent.get("session_id"):
        return []
    idle = {"tool": "", "kind": "", "text": "", "since": None}
    agents = [
        {
            "name": cm.get("title") or "agent",
            "type": cm.get("agent") or "subagent",
            "running": not cm.get("end_time"),
            **(read(child, repo)["main"] or idle),
        }
        for child, cm in metas.items()
        if cm.get("parent_session_id") == parent.get("session_id")
    ]
    return sorted(agents, key=lambda a: not a["running"])


def _recent_main(d: Path, meta: dict, root: Path, now: float) -> bool:
    """A main session (no subagent) of this repository, written in the last half hour."""
    return not meta.get("parent_session_id") and belongs(meta, root) and now - updated(d) <= WINDOW_S


def _listed(d: Path, meta: dict, *, agents: list[dict], seen: dict, now: float) -> dict:
    """One session in the Activity page's shape."""
    last = updated(d)
    return {
        "id": meta.get("session_id") or d.name,
        "source": "vibe",
        "title": sv.mask(meta.get("title") or ""),
        "history": seen["history"],
        "long": seen["history"] > measure.LONG,
        "prompt": sv.mask(seen["prompts"][-1][:300]) if seen["prompts"] else "",
        "busy": now - last < QUIET_S,
        "updated": last,
        "main": seen["main"],
        "agents": agents,
        "earlier": 0,
        "images": seen["images"],
        "whole": seen["whole"],
        "budget": measure.budget(seen["images"], seen["whole"]),
    }


def sessions(root: Path, home: Path, now: float) -> list[dict]:
    """This repository's Vibe sessions written in the last half hour, in the Activity page's shape."""
    metas, repo = _metas(folder(home)), sv.Repo(root)
    return [
        _listed(d, meta, agents=_agents(meta, metas, repo), seen=read(d, repo), now=now)
        for d, meta in metas.items()
        if _recent_main(d, meta, root, now)
    ]
