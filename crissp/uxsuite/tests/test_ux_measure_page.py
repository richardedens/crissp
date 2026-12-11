"""E11-F8-01: what measure.js finds on a page, pinned before it was split per check: the browser's own checks of the
measured rules (E7-F2-02) run in node on a stand-in page whose elements say their box, their style and their style
when focused. The stand-in answers only the selectors measure.js asks today, so a changed selector fails here too."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

MEASURE = Path(__file__).resolve().parents[1] / "measure.js"

STAND_IN = r"""
const specs = %(specs)s, given = %(given)s;
global.innerWidth = 1000; global.innerHeight = 800;
const BASE = { display: "block", visibility: "visible", opacity: "1", overflowX: "visible", textOverflow: "clip",
  outlineStyle: "none", outlineWidth: "0px", boxShadow: "none", borderColor: "black", backgroundColor: "rgb(255, 255, 255)",
  backdropFilter: "none", backgroundImage: "none" };
const said = [];
const element = s => {
  const e = { tagName: s.tag || "DIV", className: s.className || "", type: s.type, form: s.form ? {} : null,
    textContent: s.text ?? "", children: { length: s.children || 0 }, scrollWidth: s.scrollWidth || 0,
    clientWidth: s.clientWidth || 0, spec: s,
    getBoundingClientRect: () => ({ left: s.box[0], top: s.box[1], width: s.box[2], height: s.box[3] }),
    getClientRects: () => ({ length: s.rects ?? 1 }),
    getAttribute: k => (s.attrs || {})[k] ?? null,
    parentElement: { closest: sel => (sel === "p, li, td" && s.inText ? {} : null) },
    focus: () => { if (!s.unfocusable) document.activeElement = e; }, blur: () => said.push("blurred") };
  return e;
};
const all = specs.map(element);
const GROUPS = {
  "body *": () => true,
  "a[href], button, input:not([type=hidden]), select, textarea, [role=button], [role=link], [tabindex]:not([tabindex='-1'])":
    e => (e.spec.in || []).includes("control"),
  "button, a[href], input[type=submit], [role=button]": e => (e.spec.in || []).includes("button"),
  "dialog[open], [role=dialog], [aria-modal=true], [role=menu]": e => (e.spec.in || []).includes("dialog"),
};
const before = { focus: () => said.push("focus given back") };
global.document = {
  activeElement: given.focused ? before : { blur: () => said.push("blurred") },
  querySelectorAll: sel => { if (!GROUPS[sel]) throw new Error("not asked before: " + sel); return all.filter(GROUPS[sel]); },
};
global.getComputedStyle = e => ({ ...BASE, ...e.spec.style, ...(document.activeElement === e ? e.spec.focused : {}) });
global.window = global;
require(%(file)s);
const found = window.crisspMeasure(given.checks, given.touch);
console.log(JSON.stringify({ found, said }));
"""


def measure(specs: list[dict], checks: list[str], *, touch: bool = False, focused: bool = True) -> dict:
    if not shutil.which("node"):
        pytest.skip("no node on this machine")
    given = {"checks": checks, "touch": touch, "focused": focused}
    source = STAND_IN % {"specs": json.dumps(specs), "given": json.dumps(given), "file": json.dumps(str(MEASURE))}
    done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def at(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def test_text_that_is_cut_off_or_runs_past_the_edge_is_found():
    specs = [
        {
            "text": "A very long name",
            "box": [10, 20, 100, 18],
            "scrollWidth": 200,
            "clientWidth": 100,
            "style": {"overflowX": "hidden"},
        },
        {
            "text": "Ends in dots",
            "box": [10, 40, 100, 18],
            "scrollWidth": 200,
            "clientWidth": 100,
            "style": {"overflowX": "hidden", "textOverflow": "ellipsis"},
        },
        {"text": "  Too\n  wide  ", "box": [900, 60, 200, 18], "attrs": {}},
        {"text": "wide parent", "box": [900, 80, 200, 18], "children": 1},
        {
            "text": "many",
            "box": [900, 80, 200, 18],
            "children": 4,
            "scrollWidth": 300,
            "clientWidth": 1,
            "style": {"overflowX": "clip"},
        },
        {"text": "   ", "box": [900, 100, 200, 18]},
        {"text": "gone", "box": [900, 100, 200, 18], "style": {"display": "none"}},
        {"text": "named", "box": [950, 120, 100, 18], "attrs": {"aria-label": "The   label"}},
    ]
    out = measure(specs, ["overflow"])
    assert out["found"] == [
        {"check": "overflow", "where": at(10, 20, 100, 18), "detail": '"A very long name" is cut off'},
        {"check": "overflow", "where": at(900, 60, 200, 18), "detail": '"Too wide" runs past the screen\'s edge'},
        {"check": "overflow", "where": at(950, 120, 100, 18), "detail": '"The label" runs past the screen\'s edge'},
    ]
    assert out["said"] == []  # focus is only moved by the focus check


def test_at_most_twenty_findings_per_check():
    specs = [{"text": f"t{i}", "box": [990, i, 100, 10]} for i in range(25)]
    assert len(measure(specs, ["overflow"])["found"]) == 20


def test_small_tap_targets_are_found_on_a_touch_screen_only():
    specs = [
        {"tag": "BUTTON", "text": "x", "box": [0, 0, 30, 30], "in": ["control"]},
        {
            "tag": "A",
            "text": "in a sentence",
            "box": [0, 40, 60, 16],
            "in": ["control"],
            "inText": True,
            "style": {"display": "inline"},
        },
        {"tag": "A", "text": "a block link", "box": [0, 60, 60, 16], "in": ["control"], "inText": True},
        {"tag": "BUTTON", "text": "big", "box": [0, 100, 44, 44], "in": ["control"]},
        {"tag": "BUTTON", "text": "below", "box": [0, 900, 20, 20], "in": ["control"]},
        {"tag": "BUTTON", "text": "flat", "box": [0, 200, 0, 0], "in": ["control"]},
        {"tag": "BUTTON", "text": "hidden", "box": [0, 300, 10, 10], "in": ["control"], "rects": 0},
    ]
    out = measure(specs, ["tap-targets"], touch=True)
    assert [f["detail"] for f in out["found"]] == [
        '"x" is 30 × 30, under 44 × 44',
        '"a block link" is 60 × 16, under 44 × 44',
    ]
    assert measure(specs, ["tap-targets"], touch=False)["found"] == []


@pytest.mark.parametrize(
    ("specs", "says"),
    [
        (
            [
                {"tag": "BUTTON", "text": "Huge", "box": [0, 0, 500, 500], "in": ["button"]},
                {
                    "tag": "BUTTON",
                    "text": "Pay",
                    "className": "btn primary",
                    "box": [0, 1000, 10, 10],
                    "in": ["button"],
                },
            ],
            '"Pay" starts 200 px below the first screen',
        ),
        (
            [
                {
                    "tag": "INPUT",
                    "type": "submit",
                    "form": True,
                    "box": [0, 900, 10, 10],
                    "in": ["button"],
                    "attrs": {"value": "Send"},
                },
            ],
            '"Send" starts 100 px below the first screen',
        ),
        (
            [
                {"tag": "BUTTON", "text": "small", "box": [0, 0, 10, 10], "in": ["button"]},
                {"tag": "BUTTON", "text": "Largest", "box": [0, 850, 100, 100], "in": ["button"]},
            ],
            '"Largest" starts 50 px below the first screen',
        ),
        ([{"tag": "BUTTON", "text": "On screen", "className": "cta", "box": [0, 700, 10, 10], "in": ["button"]}], None),
        ([], None),
    ],
)
def test_the_primary_action_below_the_fold_is_found(specs, says):
    found = measure(specs, ["below-fold"])["found"]
    assert found == ([{"check": "below-fold", "where": None, "detail": says}] if says else [])


def test_a_see_through_dialog_is_found():
    specs = [
        {"text": "half", "box": [0, 0, 10, 10], "in": ["dialog"], "style": {"backgroundColor": "rgba(0, 0, 0, 0.5)"}},
        {"text": "none", "box": [0, 0, 10, 10], "in": ["dialog"], "style": {"backgroundColor": "rgba(0, 0, 0, 0)"}},
        {"text": "word", "box": [0, 0, 10, 10], "in": ["dialog"], "style": {"backgroundColor": "transparent"}},
        {"text": "solid", "box": [0, 0, 10, 10], "in": ["dialog"]},
        {
            "text": "frosted",
            "box": [0, 0, 10, 10],
            "in": ["dialog"],
            "style": {"backgroundColor": "rgba(0, 0, 0, 0.5)", "backdropFilter": "blur(4px)"},
        },
        {
            "text": "pictured",
            "box": [0, 0, 10, 10],
            "in": ["dialog"],
            "style": {"backgroundColor": "rgba(0, 0, 0, 0)", "backgroundImage": "url(x.png)"},
        },
    ]
    assert [f["detail"] for f in measure(specs, ["dialog-opaque"])["found"]] == [
        "a dialog's surface is see-through (0.5)",
        "a dialog's surface is transparent",
        "a dialog's surface is transparent",
    ]


def test_a_control_without_a_visible_focus_is_found_and_focus_is_given_back():
    specs = [
        {"tag": "BUTTON", "text": "plain", "box": [0, 0, 50, 50], "in": ["control"]},
        {
            "tag": "BUTTON",
            "text": "ringed",
            "box": [0, 0, 50, 50],
            "in": ["control"],
            "focused": {"outlineStyle": "solid", "outlineWidth": "2px"},
        },
        {
            "tag": "BUTTON",
            "text": "shadowed",
            "box": [0, 0, 50, 50],
            "in": ["control"],
            "focused": {"boxShadow": "0 0 0 2px blue"},
        },
        {
            "tag": "BUTTON",
            "text": "zero ring",
            "box": [0, 0, 50, 50],
            "in": ["control"],
            "focused": {"outlineStyle": "solid", "outlineWidth": "0px"},
        },
        {"tag": "BUTTON", "text": "refuses", "box": [0, 0, 50, 50], "in": ["control"], "unfocusable": True},
        {"tag": "BUTTON", "text": "off screen", "box": [0, 900, 50, 50], "in": ["control"]},
    ]
    out = measure(specs, ["focus-visible"])
    assert [f["detail"] for f in out["found"]] == ['"plain" shows no focus']  # a changed outline counts as a change
    assert out["said"] == ["focus given back"]
    assert measure(specs, ["focus-visible"], focused=False)["said"] == ["blurred"]


def test_only_the_first_thirty_controls_are_focused():
    specs = [{"tag": "BUTTON", "text": f"b{i}", "box": [0, 0, 50, 50], "in": ["control"]} for i in range(35)]
    assert len(measure(specs, ["focus-visible"])["found"]) == 20  # thirty tried, twenty kept


def test_the_checks_run_in_one_order_whatever_the_rule_asks_first():
    specs = [
        {"tag": "BUTTON", "text": "x", "className": "primary", "box": [990, 900, 30, 30], "in": ["control", "button"]},
    ]
    found = measure(specs, ["focus-visible", "below-fold", "tap-targets", "overflow", "dialog-opaque"], touch=True)
    assert [f["check"] for f in found["found"]] == ["overflow", "below-fold"]  # off screen: no tap target, no focus
    assert measure(specs, [])["found"] == []
