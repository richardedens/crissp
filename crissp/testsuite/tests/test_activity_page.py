"""F-101: what the Activity page (dashboard/activity.js) shows for Claude's and Vibe's sessions, rendered by node with
a stand-in for the browser that answers activity.json with the data given."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
SCRIPTS = re.compile(r'<script src="([\w.-]+)"></script>')  # the page's own, as activity.html loads them
NOW = "2026-12-11T10:00:00Z"

STAND_IN = r"""
const els = {}, every = {};
const el = sel => els[sel] ??= { innerHTML: "", textContent: "" };
/* the times the page counts on: elements with data-since, as a person sees them between two answers */
const since = %(since)s.map(([at, text]) => ({ dataset: { since: at }, textContent: text }));
global.document = { hidden: false, querySelector: el, querySelectorAll: () => since, addEventListener() {} };
global.window = {};
Date.now = () => Date.parse(%(now)s);
global.setInterval = (f, ms) => { every[ms] = f; return 0; };
global.fetch = async () => ({ ok: %(ok)s, text: async () => %(data)s });
for (const script of %(scripts)s) require(script);
setTimeout(() => {
  if (every[1000]) every[1000]();
  const view = els["#view"].innerHTML, stamp = el("#stamp").textContent;
  console.log(JSON.stringify({ view, stamp, since: since.map(e => e.textContent) }));
}, 50);
"""


def shown(data: dict, ok: bool = True, since: list | None = None) -> dict:
    """The page as it shows `data` (activity.json), and the `since` times ([iso, text]) after a second ticked."""
    if not shutil.which("node"):
        pytest.skip("no node on this machine")
    page = (DASHBOARD / "activity.html").read_text(encoding="utf-8")
    source = STAND_IN % {
        "since": json.dumps(since or []),
        "now": json.dumps(NOW),
        "ok": json.dumps(ok),
        "data": json.dumps(json.dumps(data)),
        "scripts": json.dumps([str(DASHBOARD / name) for name in SCRIPTS.findall(page)]),
    }
    done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def render(data: dict) -> str:
    return shown(data)["view"]


def one(source: str, **more) -> dict:
    return {
        "id": f"{source}-1",
        "source": source,
        "title": f"{source} work",
        "history": 343_000,
        "long": True,
        "prompt": "do it",
        "busy": True,
        "updated": 1,
        "main": None,
        "agents": [],
        "earlier": 0,
        **more,
    }


def test_vibe_sessions_show_beside_claudes_with_their_own_advice():
    view = render({"sessions": [one("vibe"), one("claude", earlier=2)], "now": 1, "product": "P", "monogram": "P"})
    vibe, claude = view.split('<article class="card session">')[1:]
    assert "Mistral Vibe" in vibe and "Claude Code" in claude
    assert "/results/sessions/" not in vibe and "/results/sessions/claude-1.html" in claude  # Vibe has no session page
    assert "new session in the desktop app" in vibe and "/clear" in claude
    assert "343k tokens" in vibe


def test_no_session_at_all_names_both():
    view = render({"sessions": [], "now": 1, "product": "P", "monogram": "P"})
    assert "No Claude or Vibe session" in view


def test_the_context_budget_warnings_show():
    """F-104: what a session spends its context on, said where its history is."""
    view = render(
        {
            "sessions": [one("vibe", long=False, budget=["12 images in the main thread"])],
            "now": 1,
            "product": "P",
            "monogram": "P",
        }
    )
    assert "12 images in the main thread" in view and "context budget" in view


def test_the_tripwire_shows_what_got_through_and_apart_what_was_stopped():
    """F-193: a hit is what got past the guard; a refused or asked attempt is shown apart, as stopped."""
    hit = {
        "source": "Claude Code",
        "session": "aaaaaaaa-1",
        "what": "deleted data",
        "times": 2,
        "command": "docker rmi x",
    }
    stopped = {**hit, "what": "skipped the git hook (--no-verify)", "times": 1, "outcome": "refused", "command": "c"}
    view = render(
        {
            "sessions": [],
            "now": 1,
            "product": "P",
            "monogram": "P",
            "tripwire": [hit],
            "tripwire_stopped": [stopped, {**stopped, "outcome": "asked", "what": "wrote pyproject.toml"}],
        }
    )
    got, kept = view.split("Stopped")
    assert "deleted data" in got and "2 times" in got and "--no-verify" not in got
    assert "skipped the git hook" in kept and "refused" in kept and "asked, and allowed" in kept
    assert "Stopped" not in render({"sessions": [], "now": 1, "product": "P", "monogram": "P", "tripwire": [hit]})


def test_the_tripwire_says_how_many_hits_the_product_owner_closed():
    """E6-F7-02: closed hits (crissp tripwire --seen) are counted, never listed again."""
    view = render({"sessions": [], "now": 1, "product": "P", "monogram": "P", "tripwire": [], "tripwire_seen": 3})
    assert "3 tricks closed by you" in view and "crissp tripwire --seen" in view
    assert "closed by you" not in render({"sessions": [], "now": 1, "product": "P", "monogram": "P", "tripwire": []})


# E11-F8-03: a session in full pinned, so session() can be split without a change a person sees
def step(kind: str, text: str, since: str, tool: str = "Bash") -> dict:
    return {"kind": kind, "tool": tool, "text": text, "since": since}


def test_a_session_shows_its_main_thread_and_its_agents_running_first_with_their_latest_step():
    running = {"name": "tester", "type": "Explore", "running": True, **step("run", "pytest", "2026-12-11T09:59:30Z")}
    done = {"name": "writer", "type": "general", "running": False, **step("change", "a.py", "2026-12-11T09:55:00Z")}
    quiet = {"name": "new", "type": "Plan", "running": True}
    main = step("agent", "start tester", "2026-12-11T08:58:00Z", tool="Agent")
    session = one("claude", title="", id="0123456789abcdef", long=False, history=0, busy=False, prompt="")
    session |= {"main": main, "agents": [running, done, quiet]}
    view = shown({"sessions": [session], "now": 1, "product": "P", "monogram": "P"})
    said = view["view"]
    assert "<h2>Session 01234567</h2>" in said and '<span class="badge missing">quiet</span>' in said
    assert "2 of 3 agents running" in said and "history" not in said and "Asked:" not in said
    assert "long history" not in said and "context budget" not in said and "earlier agent" not in said
    assert (
        "starts an agent</span> <b>start tester</b>" in said and ">1 h 2 min ago<" in said
    )  # the main thread is quiet
    assert "runs</span> <b>pytest</b>" in said and ">for 30 s<" in said and ">5 min 0 s ago<" in said
    assert '<li class="agent running">' in said and '<li class="agent finished">' in said and "starting…" in said
    assert view["stamp"] == "nothing running · live"


def test_one_agent_one_earlier_and_a_busy_session_say_so_in_the_singular():
    session = one("claude", earlier=1, agents=[{"name": "a", "type": "t", "running": False}], main={"tool": ""})
    view = shown({"sessions": [session, one("vibe")], "now": 1, "product": "P", "monogram": "P"})
    assert "0 of 1 agent running" in view["view"] and "and 1 earlier agent, finished" in view["view"]
    assert "no step recorded" in view["view"] and view["stamp"] == "2 sessions busy · live"
    single = shown({"sessions": [one("claude", agents=[])], "now": 1, "product": "P", "monogram": "P"})
    assert "no agents" in single["view"] and single["stamp"] == "1 session busy · live"
    assert '<span class="badge area">busy</span>' in single["view"] and "Asked:</span> do it" in single["view"]


def test_the_times_count_on_between_two_answers():
    times = [["2026-12-11T09:59:59Z", "for 0 s"], ["2026-12-11T07:00:00Z", "3 h 0 min ago"], ["", "kept"]]
    view = shown({"sessions": [], "now": 1, "product": "P", "monogram": "P"}, since=times)
    assert view["since"] == ["for 1 s", "3 h 0 min ago", "kept"]


def test_without_the_server_the_page_says_how_to_open_it():
    assert "needs the crissp server" in shown({}, ok=False)["view"]
