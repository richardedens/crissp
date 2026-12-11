"""The UX suite's page (web/index.html and its scripts) run by node with a stand-in for the browser, so a test reads what
a person would see and does what a person would do: the stand-in keeps the HTML each element is given, finds the
elements a selector names in that HTML, and clicks, presses keys and submits forms through the page's own handlers.
The API answers with the state a test gives; every write is kept, and answered as the test says."""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

WEB = Path(__file__).resolve().parents[1] / "web"
LOOK = WEB.parents[1] / "look" / "look.js"

STAND_IN = r"""
const fs = require("fs"), path = require("path");
const WEB = %(web)s, LOOK = %(look)s;
const state = %(state)s, answers = %(answers)s;
const out = [], posts = [], said = [];
const ATTR = /\s([\w:-]+)(?:="([^"]*)")?/g, TAG = /<(\w+)((?:\s+[\w:-]+(?:="[^"]*")?)*)\s*\/?>/g;
const attrsOf = text => Object.fromEntries([...text.matchAll(ATTR)].map(m => [m[1], m[2] ?? ""]));
const camel = k => k.slice(5).replace(/-(\w)/g, (_, c) => c.toUpperCase());
/* one compound selector (tag.class[attr="v"]:not([attr])) against a tag and its attributes */
function matches(tag, attrs, sel) {
  return sel.split(",").map(s => s.trim()).some(one => {
    const not = [...one.matchAll(/:not\((.*?)\)/g)].map(m => m[1]);
    const rest = one.replace(/:not\(.*?\)/g, "");
    const name = rest.match(/^[a-z]+/i), classes = [...rest.replace(/\[.*?\]/g, "").matchAll(/\.([\w-]+)/g)].map(m => m[1]);
    const conds = [...rest.matchAll(/\[([\w-]+)(?:="([^"]*)")?\]/g)];
    const cls = (attrs.class || "").split(/\s+/);
    return (!name || name[0].toLowerCase() === tag.toLowerCase()) && classes.every(c => cls.includes(c))
      && conds.every(([, k, v]) => k in attrs && (v === undefined || attrs[k] === v))
      && not.every(n => !matches(tag, attrs, n));
  });
}
function found(tag, attrs) {
  const node = { tagName: tag.toUpperCase(), attrs, textContent: "", style: {}, complete: true,
    dataset: new Proxy({}, {
      get: (_, k) => Object.entries(attrs).find(([a]) => a.startsWith("data-") && camel(a) === k)?.[1],
      set: (_, k, v) => { attrs["data-" + k.replace(/[A-Z]/g, c => "-" + c.toLowerCase())] = v; return true; } }),
    getAttribute: k => attrs[k] ?? null, setAttribute: (k, v) => { attrs[k] = v; },
    closest: sel => (matches(tag, attrs, sel) ? node : null), querySelector: () => null, querySelectorAll: () => [],
    addEventListener() {}, scrollIntoView() { said.push("scrolled to " + attrs.id); },
    click() { return fire("click", { target: node }); } };
  return node;
}
const tagsIn = html => [...(html || "").matchAll(TAG)].map(m => found(m[1], attrsOf(m[2])));
const els = {}, listeners = {};
const page = fs.readFileSync(path.join(WEB, %(page)s), "utf8");
function el(id) {
  return els[id] ??= { id, innerHTML: "", textContent: "", value: "", className: "", open: false, returnValue: "",
    style: {}, firstElementChild: { style: {} },
    showModal() { this.open = true; if (id === "#why") setTimeout(() => this.answer(answers.ask.shift()), 0); },
    answer(a) {  // the product owner's words, or null: they cancel
      this.returnValue = a === null ? "cancel" : "ok"; el("#why-text").value = a ?? ""; this.open = false; this.onclose();
    },
    close() { this.open = false; (this.closers || []).forEach(f => f()); },
    addEventListener(kind, f) { if (kind === "close") (this.closers ||= []).push(f); },
    querySelector: sel => tagsIn(els[id].innerHTML).find(n => matches(n.tagName, n.attrs, sel.split(" ").pop())) || null,
    querySelectorAll: sel => tagsIn(els[id].innerHTML).filter(n => matches(n.tagName, n.attrs, sel.split(" ").pop())) };
}
const roots = () => [page, ...Object.values(els).map(e => e.innerHTML)].join("\n");
const query = sel => {
  if (/^#[\w-]+$/.test(sel)) return [el(sel)];
  if (sel.startsWith("dialog[open]")) return ["#why", "#viewer"].filter(d => el(d).open).map(el)
    .concat(sel.includes("form.edit") && /<form class="card edit"/.test(el("#view").innerHTML) ? [{}] : []);
  if (sel === ".top h1" || sel === ".top .logo") return [el(sel)];
  const last = sel.split(" ").pop();
  return tagsIn(roots()).filter(n => matches(n.tagName, n.attrs, last));
};
const on = (where, kind, f) => { ((listeners[where] ||= {})[kind] ||= []).push(f); };
async function fire(kind, e, where = "document") {
  const event = { preventDefault() { event.prevented = true; }, metaKey: false, ctrlKey: false, altKey: false, ...e };
  await Promise.all((listeners[where]?.[kind] || []).map(f => f(event)));
  await settle();
  return event;
}
const settle = async () => { for (let i = 0; i < 20; i++) await new Promise(r => setTimeout(r, 0)); };
let hash = "";
global.window = global;
global.addEventListener = (kind, f) => on("window", kind, f);
global.dispatchEvent = () => {};
global.CustomEvent = function () {};
global.localStorage = { getItem: () => null, setItem() {} };
global.CSS = { escape: s => s };
global.document = { documentElement: { dataset: {} }, readyState: "complete", hidden: false, title: "",
  addEventListener: (kind, f) => on("document", kind, f),
  querySelector: sel => query(sel)[0] || null, querySelectorAll: sel => query(sel) };
Object.defineProperty(global, "location", { value: {
  get hash() { return hash; },
  set hash(v) {
    hash = v.startsWith("#") ? v : "#" + v;
    setTimeout(() => (listeners.window?.hashchange || []).forEach(f => f()), 0);
  } } });
global.history = { replaceState: (_, __, url) => { hash = url; } };
let poll = null;
global.setInterval = f => { poll = f; return 1; };
global.FormData = function (form) { return Object.entries(form.data); };
global.fetch = async (where, opts) => {
  const now = () => (state.__down ? { error: "no answer" } : JSON.parse(JSON.stringify(state)));
  if (opts?.method !== "POST") return { ok: !state.__down, statusText: "down", json: async () => now() };
  const body = JSON.parse(opts.body); posts.push({ path: where, body });
  const a = (answers.post[where] || []).shift() || {};
  return { ok: !a.error, statusText: "bad", json: async () => a };
};
const view = () => el("#view").innerHTML;
const node = sel => query(sel)[0];
const click = async sel => { const n = node(sel); if (!n) throw new Error("nothing matches " + sel); await n.click(); };
const key = (k, more = {}) => fire("keydown", { key: k, target: { closest: () => null }, ...more });
const submit = (sel, data) => { const f = node(sel); f.data = data; return fire("submit", { target: f }); };
const change = (sel, value) => { const n = node(sel); n.id = n.attrs.id; n.value = value; return fire("change", { target: n }); };
const go = async h => { location.hash = h; await settle(); };
const keep = (name, extra = {}) => out.push({ name, view: view(), tabs: el("#tabs").innerHTML, stamp: el("#stamp").textContent,
  hash, viewer: el("#viewer").open ? { title: el("#viewer-title").textContent, modes: el("#viewer-modes").innerHTML,
  body: el("#viewer-body").innerHTML, layout: el("#viewer-body").className } : null,
  posts: posts.splice(0), said: said.splice(0), ...extra });
(async () => {
  hash = %(hash)s;
  require(LOOK);
  for (const [, src] of page.matchAll(/<script src="([\w.-]+)"><\/script>/g)) require(path.join(WEB, src));
  await settle();
%(script)s
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e.stack); process.exit(1); });
"""


def run(state: dict, script: str, *, hash_: str = "", ask: list | None = None, post: dict | None = None, web=WEB):
    """Opens the page on `hash_` with `state`, runs `script` (the stand-in's helpers: go, click, key, submit, change,
    keep, view, node, state, poll) and gives what keep() kept. `ask` answers the page's questions in order (None
    cancels); `post` answers the writes per path, in order. `web` is the page's folder (its index.html is opened) or
    the page itself (another .html, such as a dashboard page)."""
    if not shutil.which("node"):
        pytest.skip("no node on this machine")
    web = Path(web)
    folder, page = (web.parent, web.name) if web.suffix == ".html" else (web, "index.html")
    source = STAND_IN % {
        "web": json.dumps(str(folder)),
        "page": json.dumps(page),
        "look": json.dumps(str(LOOK)),
        "state": json.dumps(state),
        "answers": json.dumps({"ask": ask or [], "post": post or {}}),
        "hash": json.dumps(hash_),
        "script": script,
    }
    done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def text(html: str) -> str:
    """What a person reads in the HTML: the tags gone, the spaces folded."""
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).strip()


SHOTS = [
    {
        "device": "laptop",
        "n": 1,
        "title": "Home",
        "url": "/ux/shots/first-visit/laptop/01.png",
        "path": "x",
        "measured": [
            {"check": "overflow", "rule": "06-fit", "where": {"x": 10, "y": 20, "w": 300, "h": 18}, "detail": "cut"},
            {"check": "below-fold", "rule": "01-fold", "where": None, "detail": "Pay is low"},
            {"check": "odd-check", "where": {"x": 1, "y": 2, "w": 3, "h": 4}, "detail": "odd"},
        ],
    },
    {
        "device": "phone",
        "n": 1,
        "title": "Home",
        "url": "/ux/shots/first-visit/phone/01.png",
        "path": "x",
        "measured": [],
    },
    {"device": "phone", "n": 2, "title": "Pay", "error": "timed out", "path": ""},
]
ROUND = {
    "summary": "Mostly clear.",
    "scores": {"tech": 7, "phone": 5, "ux": "n/a"},
    "consensus": ["The start is clear"],
    "disputes": [{"topic": "Colour", "positions": [{"persona": "tech", "position": "fine"}]}, {"topic": "Bare"}],
    "advice": [
        {
            "priority": "should",
            "effort": "S",
            "title": "Bigger button",
            "detail": "Make it bigger.",
            "personas": ["tech", "phone"],
            "shot": "laptop 1",
            "rule": "08-acc",
            "where": {"x": 100, "y": 200, "w": 50, "h": 40},
        },
        {"priority": "must", "title": "Say the price", "detail": "Show it.", "personas": [], "shot": "phone 9"},
        {"priority": "could", "title": "Calmer", "detail": "Less."},
    ],
}
DEBATE = {
    "reviews": [
        {
            "persona": "tech",
            "score": 7,
            "good": ["fast"],
            "problems": [
                {"severity": "blocker", "title": "No price", "shot": "laptop 1", "detail": "where"},
                {"severity": "major", "title": "Small"},
                {"title": "Minor one", "shot": "phone 7"},
            ],
            "ideas": ["an idea", {"title": "titled"}, {"x": 1}],
        },
        {"persona": "ghost"},
    ],
    "rebuttals": [
        {
            "persona": "tech",
            "round": 2,
            "disagree": [{"with": "phone", "point": "size", "why": "fits"}, {"point": "colour"}],
            "agree": ["plain", {"with": "ux", "point": "calm"}, {}],
            "changed_my_mind": ["now", {"a": 1}],
        },
        {"persona": "phone"},
    ],
}
STATE = {
    "product": "Example Shop",
    "monogram": "E",
    "about": "A shop for tests.",
    "url": "http://localhost:5173",
    "personas": [
        {
            "key": "tech",
            "name": "Sam",
            "role": "engineer",
            "device": "desktop",
            "on": True,
            "brief": "Reads states.",
            "jobs": ["Buy", "Return"],
            "moderator": False,
        },
        {
            "key": "phone",
            "name": "Mo",
            "role": "student",
            "device": "mobile",
            "on": False,
            "brief": "Thumbs.",
            "jobs": [],
            "moderator": False,
        },
        {
            "key": "ux",
            "name": "Ada",
            "role": "UX expert",
            "device": "both",
            "on": True,
            "brief": "Moderates.",
            "jobs": [],
            "moderator": True,
        },
    ],
    "personas_from": "team.json",
    "rules": [
        {
            "id": "08-acc",
            "title": "Accessible",
            "severity": "must",
            "on": True,
            "text": "Big targets.",
            "measure": ["tap-targets", "focus-visible"],
        },
        {"id": "09-plain", "title": "Plain words", "severity": "could", "on": False, "text": "No jargon."},
    ],
    "rules_from": "PRINCIPLES.md",
    "proposed": [
        {
            "id": "proposed/calm",
            "title": "Calm",
            "severity": "should",
            "text": "Fewer colours.",
            "walks": ["first-visit", "gone"],
        },
    ],
    "walks": [
        {
            "id": "first-visit",
            "title": "First visit",
            "steps": 6,
            "need": None,
            "shot_at": "2026-12-02T10:00:00",
            "shots": SHOTS,
            "rounds": [
                {
                    "version": 1,
                    "status": {"phase": "done"},
                    "result": ROUND,
                    "debate": DEBATE,
                    "request": {"at": "2026-12-01T09:00:00"},
                },
                {"version": 2, "status": {"phase": "running", "note": "started"}, "result": None, "debate": None},
            ],
            "proposals": [
                {
                    "key": "first-visit#v1",
                    "version": 1,
                    "status": {"phase": "done"},
                    "result": {
                        "title": "Calmer",
                        "summary": "A calmer home.",
                        "changes": [
                            {"priority": "must", "what": "Price up", "why": "seen"},
                            {"what": "Less", "why": ""},
                        ],
                        "open_questions": ["Which blue?"],
                    },
                    "mockup": "/ux/proposals/first-visit/v1/index.html",
                    "verdict": {"verdict": "approve", "at": "2026-12-01T12:00:00"},
                    "pbi": "E2-F1-01",
                    "built": {"verdict": "send-back", "reason": "not yet", "at": "2026-12-02T11:00:00"},
                    "check": {
                        "verdict": "ready",
                        "moderator": "Ada",
                        "summary": "Good.",
                        "found": [{"severity": "must", "what": "Contrast", "fixed": True}, {"what": "Size"}],
                        "remaining": ["Icons"],
                    },
                    "request": {"focus": "the price"},
                },
                {
                    "key": "first-visit#v2",
                    "version": 2,
                    "status": {"phase": "failed", "note": "broke"},
                    "result": None,
                    "mockup": None,
                    "verdict": None,
                    "pbi": None,
                    "built": None,
                },
            ],
        },
        {
            "id": "checkout",
            "title": "Checkout",
            "steps": 3,
            "need": None,
            "shot_at": None,
            "shots": [],
            "rounds": [],
            "proposals": [
                {
                    "key": "checkout#v1",
                    "version": 1,
                    "status": {"phase": "done"},
                    "result": {"title": "", "summary": "Plain."},
                    "mockup": "/ux/proposals/checkout/v1/index.html",
                    "verdict": {"verdict": "reject", "at": "2026-12-01T12:00:00"},
                    "pbi": None,
                    "built": None,
                },
            ],
        },
        {
            "id": "need-walk",
            "title": "A need",
            "steps": 1,
            "need": "need-1",
            "shot_at": "2026-12-01T00:00:00",
            "shots": [
                {"device": "phone", "n": 1, "title": "Start", "url": "/ux/shots/need-walk/phone/01.png", "path": "x"},
                {"device": "laptop", "n": 1, "title": "Start", "url": "/ux/shots/need-walk/laptop/01.png", "path": "x"},
            ],
            "rounds": [{"version": 1, "status": {"phase": "queued"}, "result": None, "debate": None}],
            "proposals": [
                {
                    "key": "need-walk#v1",
                    "version": 1,
                    "status": {"phase": "done"},
                    "result": {"title": "Returns", "summary": "A returns page."},
                    "mockup": "/ux/proposals/need-walk/v1/index.html",
                    "verdict": {"verdict": "approve", "at": "2026-12-05T00:00:00"},
                    "pbi": None,
                    "built": None,
                    "check": {"verdict": "not-ready"},
                },
            ],
        },
    ],
    "map": {
        "at": "2026-12-01T08:00:00",
        "url": "http://localhost:5173",
        "crawled": True,
        "gaps": 1,
        "areas": {"shop": 1, "account": 1},
        "skipped": ["broken.png"],
        "screens": [
            {
                "key": "/",
                "title": "Home",
                "area": "shop",
                "found_by": ["crawl", "test"],
                "gaps": [],
                "linked_from": [],
                "walks": ["first-visit"],
                "tests": ["test_home"],
                "shots": [
                    {"device": "phone", "url": "/m/home-phone.png", "source": "crawl"},
                    {"device": "laptop", "url": "/m/home-laptop.png", "source": "test"},
                ],
            },
            {
                "key": "/account",
                "title": "Account",
                "area": "account",
                "found_by": ["walk"],
                "gaps": ["no link reaches it", "no walk looks at it"],
                "linked_from": ["/"],
                "walks": [],
                "tests": [],
                "shots": [],
            },
            {
                "key": "/cart",
                "title": "Cart",
                "area": "shop",
                "found_by": ["crawl"],
                "gaps": ["no walk looks at it"],
                "linked_from": ["/"],
                "walks": [],
                "tests": [],
                "shots": [{"device": "phone", "url": "/m/cart.png", "source": "crawl"}],
            },
        ],
    },
    "discovery": [
        {
            "version": 1,
            "status": {"phase": "done"},
            "request": {"at": "2026-12-01T07:00:00"},
            "result": {
                "summary": "Returns are impossible.",
                "jobs": [
                    {"persona": "tech", "job": "Buy", "verdict": "done", "screens": ["/", "/cart"]},
                    {
                        "persona": "tech",
                        "job": "Return",
                        "verdict": "impossible",
                        "inferred": True,
                        "why": "no page",
                        "gave_up_at": "/account",
                    },
                    {"persona": "phone", "job": "Pay", "verdict": "hard", "screens": []},
                    {"persona": "ghost", "job": "Odd", "verdict": "odd"},
                ],
                "needs": [
                    {
                        "title": "Returns",
                        "detail": "A way back.",
                        "personas": ["tech"],
                        "jobs": ["Return"],
                        "screens": ["/account"],
                    },
                    {"title": "Faster pay", "detail": "Fewer steps."},
                    {"title": "Rejected", "detail": "No."},
                ],
            },
            "needs": [
                {"id": "need-1", "verdict": {"verdict": "approve"}},
                {"id": "need-2", "verdict": None},
                {"id": "need-3", "verdict": {"verdict": "reject"}},
            ],
        },
        {"version": 2, "status": {"phase": "running", "note": "on it"}, "result": None, "needs": []},
        {
            "version": 3,
            "status": {"phase": "done"},
            "request": {"at": "2026-12-03T07:00:00"},
            "result": {"summary": "All fine.", "jobs": [], "needs": []},
            "needs": [],
        },
    ],
    "review": {
        "steps": ["new", "seen", "discussed", "decided", "designed", "approved", "built", "accepted"],
        "screens": [
            {
                "walk": "first-visit",
                "title": "First visit",
                "area": "shop",
                "status": "built",
                "step": 6,
                "waits": "you",
                "next": "accept what was built, or send it back",
                "open": [1, 2],
                "must": 1,
                "design": "first-visit#v1",
            },
            {
                "walk": "checkout",
                "title": "Checkout",
                "area": "shop",
                "status": "decided",
                "step": 3,
                "waits": "team",
                "next": "ask the team for a design",
                "open": [],
                "must": 0,
                "design": None,
            },
            {
                "walk": "need-walk",
                "title": "A need",
                "area": "account",
                "status": "new",
                "step": 0,
                "waits": None,
                "next": "shoot it",
                "open": [],
                "must": 0,
                "design": "need-walk#v1",
            },
        ],
        "progress": {
            "new": 1,
            "seen": 0,
            "discussed": 0,
            "decided": 1,
            "designed": 0,
            "approved": 0,
            "built": 1,
            "accepted": 0,
        },
        "total": 3,
        "waiting": 1,
    },
    "held": {"first-visit/r1/a2": {"verdict": "later", "by": "rule/08-acc"}},
    "verdicts": {
        "first-visit/r1/a0": {"verdict": "agree"},
        "first-visit#v1": {"verdict": "approve", "at": "2026-12-01T12:00:00"},
        "first-visit#v1/built": {"verdict": "send-back", "reason": "not yet"},
        "rule/08-acc": {"verdict": "disagree", "reason": "too strict"},
        "need-1": {"verdict": "approve"},
        "need-3": {"verdict": "reject"},
    },
    "queue": [{"kind": "round", "walk": "checkout"}],
    "team": {"running": [{"kind": "round"}], "slots": 3, "text": "1 of 3 at work."},
}


def state(**changes) -> dict:
    """The example state, with `changes` on top."""
    return {**copy.deepcopy(STATE), **changes}
