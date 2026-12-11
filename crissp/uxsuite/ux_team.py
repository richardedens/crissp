"""The virtual team at work: rounds (look, debate, advice) and proposals (a design for a walk), several at once, the rest
in a queue.

A round looks at one walk's screenshots: every persona reviews on their own device, they debate each other for the
configured number of rounds, and the moderator turns it into advice for that walk (must · should · could, effort S/M/L,
who asked). A proposal is the designer's answer to a walk (proposal.json and a self-contained mockup.html in both
themes), checked once by the moderator, made on request with an optional focus. A discovery round (E7-F3-02) is about
the whole product: every persona tries their own jobs on the mapped screens (ux_map) and says done, hard or impossible,
and the moderator turns what cannot be done into needs (ux_discovery).

Each run is one headless run of an agent CLI that is installed (F-103): Claude Code (`claude -p`) or Mistral Vibe
(`vibe -p`); CRISSP_UX_CLI picks one, else Claude Code when it is installed, else Vibe. Either way it is read-only but
for its own folder under results/, by the CLI's own permission rules: no shell, no web, no MCP servers, never a .env
file. Claude Code may read the repository and use agents; Vibe works in the run's folder (its working directory:
writes anywhere else are refused), may read only the UX suite and the agreement, and plays the personas itself. It
uses the login of whoever runs it: no key in the repository. CRISSP_UX_MODEL picks the model.

Up to `parallel` runs at once (team.json; UXSUITE_PARALLEL overrides it), never two for the same walk and kind, and none
while a check run holds crissp/testsuite/results/.run.lock: the machine stays quiet for the tests. What cannot start now
waits in results/queue.jsonl; drain() starts the next ones as places free up (the suite's server calls it).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import ux_cards
from ux_config import Suite, speak
from ux_prompts import discovery_prompt, proposal_prompt, round_prompt

KINDS = ("round", "proposal", "discovery")
PREFIX = {"round": "r", "proposal": "v", "discovery": "d"}
RESULT = {"round": "round.json", "proposal": "proposal.json", "discovery": "discovery.json"}
FOLDER = {"round": "rounds", "proposal": "proposals", "discovery": "discovery"}
PRODUCT = "product"  # a discovery round is about the whole product, not one walk: this is its "walk"
STALE = 600  # a run started by another process counts as running while its log grew in the last ten minutes
popen = subprocess.Popen  # the tests stand in for it: no Claude run in a test
which = shutil.which  # and for this: which agent CLIs are installed
RUNNERS = ("claude", "vibe")
_running: dict[str, object] = {}  # the runs this process started: their folder → the process
_busy = threading.Lock()
_qlock = threading.RLock()


class Busy(ValueError):  # noqa: N818 - read as "the team is busy"; the name is its message
    """A run cannot start now."""


class Full(Busy):
    """Every place is taken, or a check run holds the machine: the request can wait in the queue."""


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def slots(conf: dict) -> int:
    try:
        return max(1, int(os.environ.get("UXSUITE_PARALLEL") or conf["parallel"]))
    except ValueError:
        return conf["parallel"]


def folder(suite: Suite, kind: str, walk: str) -> Path:
    return suite.results / FOLDER[kind] / walk


def _load(path: Path):
    try:
        return json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def _numbers(base: Path, prefix: str) -> list[int]:
    return sorted(int(p.name[1:]) for p in base.glob(f"{prefix}*") if p.is_dir() and p.name[1:].isdigit())


def versions(suite: Suite, kind: str, walk: str) -> list[dict]:
    """Every round or proposal of a walk, oldest first: what was asked, how far it is, and its result once there."""
    out = []
    base = folder(suite, kind, walk)
    for n in _numbers(base, PREFIX[kind]):
        vdir = base / f"{PREFIX[kind]}{n}"
        status = _load(vdir / "status.json") or {}
        proc = _running.get(str(vdir))
        if proc is not None and proc.poll() is not None and status.get("phase") != "done":
            status = {**status, "phase": "failed", "note": f"the run stopped (exit code {proc.returncode})"}
        rel = vdir.relative_to(suite.results).as_posix()
        row = {
            "version": n,
            "key": f"{walk}#{PREFIX[kind]}{n}",
            "request": _load(vdir / "request.json"),
            "status": status,
            "result": _load(vdir / RESULT[kind]),
            "check": _load(vdir / "check.json"),
            "mockup": f"/ux/results/{rel}/mockup.html" if (vdir / "mockup.html").is_file() else None,
        }
        if kind == "round":  # the debate as far as it got (F-80): every first look and every answer, live while it runs
            row["debate"] = _load(vdir / "debate.json")
        out.append(row)
    return out


def shots(suite: Suite, walk: str) -> list[dict]:
    """The walk's screenshots as the last shoot left them: per shot its device, title and file, or where it got stuck."""
    listed = _load(suite.results / "shots" / walk / "shots.json") or []
    out = []
    for s in listed:
        path = suite.results / "shots" / walk / str(s.get("file", ""))
        found = not s.get("error") and path.is_file()
        out.append(
            {
                "device": s.get("device"),
                "n": s.get("n"),
                "title": s.get("title", ""),
                "error": s.get("error"),
                "at": s.get("path"),
                "measured": s.get("measured") or [],
                "path": str(path) if found else None,
                "url": f"/ux/results/shots/{walk}/{s['file']}" if found else None,
            }
        )
    return out


def shot_at(suite: Suite, walk: str) -> str | None:
    """When the walk was last shot (its shots.json), or None: a built design is judged on shots taken after it was
    approved (E7-F5-01)."""
    listed = suite.results / "shots" / walk / "shots.json"
    return (
        datetime.fromtimestamp(listed.stat().st_mtime, UTC).isoformat(timespec="seconds") if listed.is_file() else None
    )


def decisions(suite: Suite) -> list[dict]:
    """Every verdict of the product owner, oldest first (results/decisions.jsonl)."""
    log = suite.results / "decisions.jsonl"
    lines = log.read_text().splitlines() if log.is_file() else []
    return [json.loads(x) for x in lines if x.strip()]


# ------------------------------------------------------------------------------------------------------- the queue


def queue(suite: Suite) -> list[dict]:
    path = suite.results / "queue.jsonl"
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()] if path.is_file() else []


def _write_queue(suite: Suite, q: list[dict]) -> None:
    suite.results.mkdir(parents=True, exist_ok=True)
    (suite.results / "queue.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in q))


def key(kind: str, walk: str) -> str:
    return f"{kind}:{walk}"


def enqueue(suite: Suite, kind: str, walk: str, focus: str = "", front: bool = False) -> bool:
    """Add a request once (one already waiting is not added again); True when it was added."""
    with _qlock:
        q = queue(suite)
        if any(key(x["kind"], x["walk"]) == key(kind, walk) for x in q):
            return False
        entry = {"kind": kind, "walk": walk, "focus": focus, "at": now()}
        _write_queue(suite, [entry, *q] if front else [*q, entry])
        return True


def dequeue(suite: Suite, skip: set[str] | frozenset = frozenset()) -> dict | None:
    """Take the first request the team does not work on already (that one keeps its place)."""
    with _qlock:
        q = queue(suite)
        i = next((i for i, x in enumerate(q) if key(x["kind"], x["walk"]) not in skip), None)
        if i is None:
            return None
        _write_queue(suite, q[:i] + q[i + 1 :])
        return q[i]


def _key_of(vdir: Path) -> str:
    req = _load(vdir / "request.json") or {}
    return key(req.get("kind", "?"), req.get("walk", vdir.parent.name))


def running(suite: Suite) -> list[str]:
    """What the team works on now: runs this process started that have not ended, and runs another process started
    whose status is not finished and whose log still grows."""
    out = [_key_of(Path(d)) for d, proc in list(_running.items()) if proc.poll() is None]
    for kind in KINDS:
        for st in suite.results.glob(f"{FOLDER[kind]}/*/{PREFIX[kind]}*/status.json"):
            if str(st.parent) in _running:
                continue
            phase = (_load(st) or {}).get("phase")
            log = st.parent / "run.log"
            if phase not in ("done", "failed") and log.is_file() and time.time() - log.stat().st_mtime < STALE:
                out.append(_key_of(st.parent))
    return list(dict.fromkeys(out))


def why_not(suite: Suite, conf: dict, wanted: str | None = None) -> tuple[str | None, str | None]:
    """(None, None) when a run can start; ("same", why) when the team works on this very request; ("lock" | "full",
    why) when it can wait in the queue."""
    run, n, waiting = running(suite), slots(conf), len(queue(suite))
    rest = f"; {waiting} waiting" if waiting else ""
    if wanted and wanted in run:
        return "same", "the team is already working on this"
    if suite.lock.exists():
        return "lock", "a check run is going on; the team waits until it is done" + rest
    if len(run) >= n:
        return "full", f"the team works on {len(run)} things at once, the most it may{rest}"
    return None, None


def state(suite: Suite, conf: dict) -> dict:
    """What the team does now, for the page and ux.sh --status: what runs, the places, what waits, in one sentence."""
    run, n, q, lock = running(suite), slots(conf), queue(suite), suite.lock.exists()
    if lock:
        text = "A check run is going on: the team starts nothing new until it is done."
    elif run:
        text = f"The team works on {len(run)} of the {n} things it can do at once."
    else:
        text = f"The team is free (up to {n} at once)."
    if q:
        text += f" {len(q)} waiting."
    return {
        "running": run,
        "slots": n,
        "free": max(0, n - len(run)),
        "waiting": [key(x["kind"], x["walk"]) for x in q],
        "lock": lock,
        "text": text,
    }


def drain(suite: Suite, conf: dict, begin) -> list[str]:
    """Start queued requests while places are free and no check run holds the machine; begin(entry) starts one. A
    request that finds the places full meanwhile goes back to the front; any other failure drops it (reported), so a
    bad request never stops the queue."""
    started: list[str] = []
    while not suite.lock.exists():
        run = running(suite)
        if len(run) >= slots(conf):
            break
        nxt = dequeue(suite, set(run))
        if not nxt:
            break
        try:
            begin(nxt)
        except Full:
            enqueue(suite, nxt["kind"], nxt["walk"], nxt.get("focus", ""), front=True)
            break
        except Exception as e:
            print(f"queue: {key(nxt['kind'], nxt['walk'])}: {e}", file=sys.stderr)
            continue
        started.append(key(nxt["kind"], nxt["walk"]))
    return started


# ------------------------------------------------------------------------------------------------------- the runs


VIBE_ALONE = """
ON THIS RUN (Mistral Vibe): there are no agents here. Do the stages yourself, one after the other:
play every persona and the moderator yourself, each in turn and in their own voice, never mixing them, and write the
same files."""


def runner() -> str:
    """F-103: the agent CLI the team runs on: CRISSP_UX_CLI, else Claude Code when it is installed, else Vibe."""
    asked = os.environ.get("CRISSP_UX_CLI")
    if asked:
        if asked not in RUNNERS:
            raise ValueError(speak(f"CRISSP_UX_CLI must be one of {', '.join(RUNNERS)}, not {asked!r}"))
        return asked
    return next((name for name in RUNNERS if which(name)), "claude")


def _claude(suite: Suite, vdir: Path, prompt: str) -> tuple[list[str], dict]:
    never = [f"Read(/{suite.root}/**/.env)", f"Read(/{suite.root}/**/.env.*)"]
    cmd = [
        "claude",
        "-p",
        prompt,
        "--output-format",
        "stream-json",
        "--verbose",
        "--no-session-persistence",
        "--strict-mcp-config",
        "--permission-mode",
        "default",
        "--allowedTools",
        "Read",
        "Glob",
        "Grep",
        "Agent",
        f"Write(/{vdir}/**)",
        f"Edit(/{vdir}/**)",
        "--disallowedTools",
        "Bash",
        "WebFetch",
        "WebSearch",
        "NotebookEdit",
        *never,
    ]
    return cmd, {"cwd": suite.root}


def _vibe(suite: Suite, vdir: Path, prompt: str) -> tuple[list[str], dict]:
    """F-103: Vibe headless in the run's own folder (its working directory, so outside_workdir=deny refuses a write
    anywhere else), only read_file, write_file and edit (no bash, no web, no agents), MCP off, and reading allowed
    only in the UX suite and the agreement, never a .env (Vibe's VIBE_* settings for this run alone)."""
    cmd = [
        "vibe",
        "-p",
        prompt + VIBE_ALONE,
        "--output",
        "streaming",
        "--approval-policy",
        "accept-edits",
        "--enabled-tools",
        "read_file",
        "--enabled-tools",
        "write_file",
        "--enabled-tools",
        "edit",
    ]
    env = os.environ | {
        "VIBE_ENABLE_MCP": "false",
        "VIBE_OUTSIDE_WORKDIR": "deny",
        "VIBE_TOOLS__READ_FILE__ALLOWLIST": json.dumps(
            [f"vibe-path:directory_recursive:{suite.here}", f"vibe-path:exact:{suite.root / 'CLAUDE.md'}"]
        ),
        "VIBE_TOOLS__READ_FILE__DENYLIST": json.dumps(["**/.env", "**/.env.*"]),
    }
    return cmd, {"cwd": vdir, "env": env}


def _launch(suite: Suite, vdir: Path, prompt: str) -> None:
    cmd, where = (_vibe if runner() == "vibe" else _claude)(suite, vdir, prompt)
    if os.environ.get("CRISSP_UX_MODEL"):
        cmd += ["--model", os.environ["CRISSP_UX_MODEL"]]
    with open(vdir / "run.log", "w") as log:  # the run keeps its own copy of the file
        _running[str(vdir)] = popen(
            cmd, **where, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True
        )


def _walk_of(conf: dict, walk_id: str) -> dict:
    walk = conf["walks"].get(walk_id)
    if walk is None:
        raise ValueError(f"unknown walk {walk_id!r} (known: {', '.join(conf['walks']) or 'none'})")
    return walk


def _ready(suite: Suite, conf: dict, kind: str, walk: dict) -> list[dict]:
    """The walk's screenshots, once a run of this kind may start on it: a place free, and something to look at (a
    design request from discovery may start without screenshots)."""
    code, why = why_not(suite, conf, key(kind, walk["id"]))
    if code:
        raise (Busy if code == "same" else Full)(why)
    seen = shots(suite, walk["id"])
    if not any(s["path"] for s in seen) and not (kind == "proposal" and walk.get("brief")):
        raise ValueError(speak(f"the walk {walk['id']} has no screenshots yet: crissp/ux.sh --shoot {walk['id']}"))
    return seen


def _inputs(suite: Suite, kind: str, walk_id: str, vdir: Path) -> None:
    """What a run reads: the walk's earlier rounds, designs and verdicts, the rules, and for a design the last round."""
    mine = [d for d in decisions(suite) if d["id"].startswith((walk_id + "/", walk_id + "#"))]
    earlier = {k: [v["result"] for v in versions(suite, k, walk_id) if v["result"]] for k in ("round", "proposal")}
    context = {"rounds": earlier["round"], "proposals": earlier["proposal"], "decisions": mine}
    (vdir / "inputs" / "context.json").write_text(json.dumps(context, ensure_ascii=False, indent=1))
    (vdir / "inputs" / "rules.md").write_text(ux_cards.rules_for_a_run(ux_cards.rules(suite)))
    (vdir / "status.json").write_text(json.dumps({"phase": "queued", "note": "the team starts"}) + "\n")
    if kind == "proposal" and earlier["round"]:
        (vdir / "inputs" / "round.json").write_text(json.dumps(earlier["round"][-1], ensure_ascii=False, indent=1))


def start(suite: Suite, conf: dict, kind: str, walk_id: str, focus: str = "") -> dict:
    """Prepare the next round or proposal of a walk and start its run; raises Busy (Full when it can wait in the queue)
    or ValueError when it cannot start."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {', '.join(KINDS)}")
    runner()  # F-103: an unknown CRISSP_UX_CLI is said before anything is made
    if kind == "discovery":
        return _discover(suite, conf, walk_id)
    walk = _walk_of(conf, walk_id)
    with _busy:
        seen = _ready(suite, conf, kind, walk)
        vdir, n = _next(suite, kind, walk_id, walk["title"], focus)
        _inputs(suite, kind, walk_id, vdir)
        if kind == "round":
            prompt = round_prompt(suite, conf, walk, vdir, seen)
        else:
            prompt = proposal_prompt(suite, conf, walk, vdir, seen, focus)
        _launch(suite, vdir, prompt)
        return {"kind": kind, "walk": walk_id, "version": n}


def _next(suite: Suite, kind: str, walk_id: str, title: str, focus: str) -> tuple[Path, int]:
    """The next run's folder, with what was asked."""
    base = folder(suite, kind, walk_id)
    n = (_numbers(base, PREFIX[kind]) or [0])[-1] + 1
    vdir = base / f"{PREFIX[kind]}{n}"
    (vdir / "inputs").mkdir(parents=True)
    req = {"kind": kind, "walk": walk_id, "title": title, "focus": focus, "version": n, "at": now()}
    (vdir / "request.json").write_text(json.dumps(req, ensure_ascii=False, indent=1) + "\n")
    return vdir, n


def _discover(suite: Suite, conf: dict, walk_id: str) -> dict:
    """Prepare and start a discovery round: the mapped screens with their pictures, earlier rounds and the verdicts on
    their needs, the rules that hold."""
    import ux_discovery
    import ux_map

    if walk_id != PRODUCT:
        raise ValueError(f"a discovery round is about the whole product: ask for it on {PRODUCT!r}")
    with _busy:
        code, why = why_not(suite, conf, key("discovery", PRODUCT))
        if code:
            raise (Busy if code == "same" else Full)(why)
        m = ux_map.load(suite)
        if not m or not m["screens"]:
            raise ValueError(speak("map the product first: crissp/ux.sh --map"))
        vdir, n = _next(suite, "discovery", PRODUCT, "The whole product", "")
        screens = ux_discovery.screens_for_a_run(suite, m)
        (vdir / "inputs" / "screens.json").write_text(json.dumps(screens, ensure_ascii=False, indent=1))
        (vdir / "inputs" / "context.json").write_text(
            json.dumps(
                {
                    "discovery": [v["result"] for v in versions(suite, "discovery", PRODUCT) if v["result"]],
                    "decisions": [d for d in decisions(suite) if d["id"].startswith(PRODUCT + "/")],
                },
                ensure_ascii=False,
                indent=1,
            )
        )
        (vdir / "inputs" / "rules.md").write_text(ux_cards.rules_for_a_run(ux_cards.rules(suite)))
        (vdir / "status.json").write_text(json.dumps({"phase": "queued", "note": "the team starts"}) + "\n")
        _launch(suite, vdir, discovery_prompt(suite, conf, vdir, screens))
        return {"kind": "discovery", "walk": PRODUCT, "version": n}


def request(suite: Suite, conf: dict, kind: str, walk_id: str, focus: str = "") -> dict:
    """The product owner asks for a round or a design: now when a place is free, otherwise into the queue (every place
    taken, or a check run); refused only when the team works on this very request already."""
    try:
        return {"started": start(suite, conf, kind, walk_id, focus)}
    except Full as why:
        enqueue(suite, kind, walk_id, focus)
        place = next(i + 1 for i, x in enumerate(queue(suite)) if key(x["kind"], x["walk"]) == key(kind, walk_id))
        return {"queued": place, "why": str(why)}
