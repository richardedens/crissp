"""F-130: what the Stages page (dashboard/stages.js) shows, rendered by node with a stand-in for the browser that
answers stages.json with the data given: the stage the work is in, the six stages in order with whose move it is, and
per stage the commands that ask Claude Code or Mistral Vibe to help with it."""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
SCRIPTS = re.compile(r'<script src="([\w.-]+)"></script>')  # the page's own, as stages.html loads them
sys.path.insert(0, str(DASHBOARD.parent / "lib"))
import stages

STAND_IN = r"""
const els = {}, handlers = {}, posts = [], copied = [], said = [];
const el = sel => els[sel] ??= { innerHTML: "", textContent: "" };
global.document = { hidden: false, querySelector: el, querySelectorAll: () => [],
  addEventListener: (kind, f) => { handlers[kind] = f; } };
global.window = {};
global.setInterval = () => 0;
/* the clipboard copies, or refuses (a page not served from localhost) */
const clipboard = { writeText: async text => { if (!%(clip)s) throw new Error("no"); copied.push(text); } };
Object.defineProperty(global, "navigator", { value: { clipboard }, configurable: true });
const answer = %(answer)s;
global.fetch = async (where, opts) => {
  if (opts?.method !== "POST") return { ok: %(ok)s, text: async () => %(data)s };
  posts.push({ where, body: JSON.parse(opts.body) });
  if (!answer) throw new Error("no UX suite");
  return { ok: answer.ok, json: async () => answer.body };
};
/* a button the person clicks: where it says what happened */
const button = dataset => {
  const place = { textContent: "", insertAdjacentHTML: (where, html) => said.push(html) };
  return { dataset, disabled: false, parentElement: { ...place, querySelector: () => place }, place };
};
for (const script of %(scripts)s) require(script);
setTimeout(async () => {
  for (const dataset of %(clicks)s) {
    const b = button(dataset);
    handlers.click({ target: { closest: () => (Object.keys(dataset).length ? b : null) } });
    await new Promise(r => setTimeout(r, 10));
    if (b.place.textContent) said.push(b.place.textContent);
    if (b.disabled) said.push("disabled");
  }
  console.log(JSON.stringify({ view: els["#view"].innerHTML, stamp: (els["#stamp"] || {}).textContent, posts, copied, said }));
}, 50);
"""


def render(data, ok: bool = True, *, clicks: list | None = None, clip: bool = True, answer: dict | None = None) -> dict:
    """The page as it shows `data` (stages.json); `clicks` are the datasets of the buttons a person clicks, the
    clipboard copies when `clip`, and the UX suite answers a start with `answer` ({ok, body}; None: no answer)."""
    if not shutil.which("node"):
        pytest.skip("no node on this machine")
    page = (DASHBOARD / "stages.html").read_text(encoding="utf-8")
    source = STAND_IN % {
        "ok": json.dumps(ok),
        "data": json.dumps(json.dumps(data)),
        "clip": json.dumps(clip),
        "answer": json.dumps(answer),
        "clicks": json.dumps(clicks or []),
        "scripts": json.dumps([str(DASHBOARD / name) for name in SCRIPTS.findall(page)]),
    }
    done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def data() -> dict:
    found = [
        stages.stage(
            "discover",
            "work",
            "Not looked at yet.",
            ["Walk home: no round yet"],
            actions=[{"label": "Start a round on “Home”", "kind": "round", "walk": "home"}],
        ),
        stages.stage("plan", "yours", "1 open decision waits for you.", [f"F-{n} <b>x</b>" for n in range(8)]),
        *(stages.stage(k, "clear", "Nothing.") for k in ("build", "verify", "review", "release")),
    ]
    return {
        "product": "Shop",
        "monogram": "S",
        "current": "plan",
        "why": "1 open decision waits for you.",
        "stages": found,
    }


def test_the_page_says_where_the_work_is_and_every_stage_with_whose_move_it_is():
    out = render(data())
    view = out["view"]
    assert out["stamp"] == "The work is in Plan · live"
    assert '<div class="big">Plan</div>' in view
    names = ["Discover", "Plan", "Build", "Verify", "Review", "Release"]
    assert [view.index(f"<h3>{n}</h3>") for n in names] == sorted(view.index(f"<h3>{n}</h3>") for n in names)
    assert view.count('class="card stage on"') == 1 and 'id="plan"' in view.split('class="card stage on"')[1][:20]
    assert (
        '<span class="badge yours">waits for you</span>' in view and '<span class="badge passed">clear</span>' in view
    )
    assert "&lt;b&gt;x&lt;/b&gt;" in view and "<b>x</b>" not in view  # what the backlog says is text, never markup
    assert "and 2 more" in view  # eight findings: six shown


def test_every_stage_asks_claude_or_vibe_and_discover_can_start_the_ux_team():
    view = render(data())["view"]
    assert 'data-copy="claude &quot;crissp: help me with Plan&quot;"' in view
    assert 'data-copy="vibe &quot;crissp: help me with Plan&quot;"' in view
    assert 'data-copy="crissp: help me with Build"' in view
    assert view.count(">Ask Claude</button>") == 6 and view.count(">Ask Vibe</button>") == 6
    assert 'data-kind="round" data-walk="home">Start a round on “Home”</button>' in view
    assert stages.PROMPTS["review"].replace("'", "&#39;") in view


def test_without_the_server_the_page_says_how_to_open_it():
    assert "crissp dashboard" in render({}, ok=False)["view"]


# E11-F8-03: the buttons pinned, so the page can be split without a change a person sees
def test_ask_copies_the_command_and_says_so_or_what_to_copy_by_hand():
    ask = [{"copy": "claude go"}, {}]  # the second click is beside the buttons: nothing happens
    out = render(data(), clicks=ask)
    assert out["copied"] == ["claude go"] and out["said"] == ["Copied: claude go"] and out["posts"] == []
    assert render(data(), clicks=ask, clip=False)["said"] == ["Copy this: claude go"]


def test_starting_a_round_asks_the_ux_suite_and_says_what_it_answered():
    start = [{"kind": "round", "walk": "home"}]
    queued = render(data(), clicks=start, answer={"ok": True, "body": {"queued": 2, "why": "one runs"}})
    assert queued["posts"] == [{"where": "/ux/api/request", "body": {"kind": "round", "walk": "home"}}]
    assert queued["said"] == ['<span class="small copied">queued, place 2: one runs</span>', "disabled"]
    started = render(data(), clicks=start, answer={"ok": True, "body": {}})["said"][0]
    assert started == '<span class="small copied">started: the UX page follows it</span>'
    refused = render(data(), clicks=start, answer={"ok": False, "body": {"error": "no <key>"}})["said"][0]
    assert refused == '<span class="small muted">no &lt;key&gt;</span>'
    silent = render(data(), clicks=start)["said"][0]
    assert silent == '<span class="small muted">The UX suite did not answer.</span>'
