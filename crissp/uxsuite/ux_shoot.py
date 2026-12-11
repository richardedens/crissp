"""The screenshots a round looks at: a walk taken in a real browser (Playwright, Chromium) on the devices the team uses.

A persona on a desktop looks at the laptop (1440 × 900), one on a mobile at the phone (390 × 844, touch), one on both
at both. shoot() writes the plan (results/shots/<walk>/plan.json) and runs this file under uv with Playwright pinned, so
nothing is installed into the repository; the browser itself comes from `playwright install chromium` (once, by the
person who runs it: never from here). The shots go to results/shots/<walk>/<device>/NN-<title>.png and are listed in
shots.json; a step that fails ends the walk on that device as "Stuck at step n", which the team sees as a finding too.

    python3 crissp/uxsuite/cli.py shoot <walk>         (crissp/ux.sh --shoot <walk>)
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import ux_cards
from ux_config import Suite

HERE = Path(__file__).resolve().parent
PLAYWRIGHT = "playwright==1.55.0"
VIEWPORTS = {
    "laptop": {"width": 1440, "height": 900, "touch": False},
    "phone": {"width": 390, "height": 844, "touch": True},
}
ON = {"desktop": ("laptop",), "mobile": ("phone",), "both": ("laptop", "phone")}


def slug(title: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", title.lower()))[:40] or "shot"


def devices(conf: dict) -> list[str]:
    """The devices the team looks on, laptop first."""
    used = {d for p in conf["personas"] if p.get("on", True) for d in ON[p["device"]]}
    return [d for d in VIEWPORTS if d in used]


def plan(suite: Suite, conf: dict, walk_id: str) -> dict:
    """What the browser does: the walk's steps on each device, and where the pictures go."""
    walk = conf["walks"].get(walk_id)
    if walk is None:
        raise ValueError(f"unknown walk {walk_id!r} (known: {', '.join(conf['walks']) or 'none'})")
    measure = [{"check": c, "rule": r["id"]} for r in ux_cards.rules(suite) if r["on"] for c in r.get("measure", [])]
    return {
        "url": conf["url"],
        "walk": walk_id,
        "out": str(suite.results / "shots" / walk_id),
        "devices": {d: VIEWPORTS[d] for d in devices(conf)},
        "steps": walk["steps"],
        "measure": measure,
        "measure_js": str(HERE / "measure.js"),
    }


def shoot(suite: Suite, conf: dict, walk_id: str, run=subprocess.run) -> tuple[int, str]:
    """Take the walk now (the old pictures of this walk go first); (exit code, what to tell the person)."""
    p = plan(suite, conf, walk_id)
    out = Path(p["out"])
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (out / "plan.json").write_text(json.dumps(p, indent=1) + "\n")
    done = run(
        [
            "uv",
            "run",
            "--quiet",
            "--no-project",
            "--with",
            PLAYWRIGHT,
            "python",
            str(HERE / "ux_shoot.py"),
            str(out / "plan.json"),
        ],
        capture_output=True,
        text=True,
    )
    if done.returncode:
        return 1, (
            f"The walk could not be shot ({conf['url']} must be running): {(done.stderr or done.stdout).strip()[-600:]}\n"
            f"The browser comes once from: uv run --no-project --with {PLAYWRIGHT} playwright install chromium"
        )
    try:
        shots = json.loads((out / "shots.json").read_text())
    except (OSError, json.JSONDecodeError):
        return 1, "The browser ended without a list of shots (shots.json)."
    stuck = [f"{s['device']}: {s['error']}" for s in shots if s.get("error")]
    taken = len(shots) - len(stuck)
    measured = [len(s["measured"]) for s in shots if s.get("measured")]
    if measured:
        stuck.append(f"measured by the browser: {sum(measured)} finding(s) on {len(measured)} shot(s)")
    return 0, (
        f"{walk_id}: {taken} screenshot(s) in {out.relative_to(suite.root)}" + "".join(f"\n  {s}" for s in stuck)
    )


def device_context(browser, out: Path, device: str, vp: dict):
    """A browser context the size of one device, its shots folder made (ux_map's capture uses it too)."""
    (out / device).mkdir(parents=True, exist_ok=True)
    return browser.new_context(
        viewport={"width": vp["width"], "height": vp["height"]},
        has_touch=vp["touch"],
        is_mobile=vp["touch"],
        reduced_motion="reduce",
    )


def _target(page, step: dict):
    return page.get_by_text(step["text"]).first if "text" in step else page.locator(step["selector"])


# What a walk's step does on the page; any other step is a shot
ACTIONS = {
    "goto": lambda page, url, step: page.goto(url + step["path"], wait_until="networkidle"),
    "click": lambda page, url, step: _target(page, step).click(),
    "fill": lambda page, url, step: page.locator(step["selector"]).fill(str(step["value"])),
    "press": lambda page, url, step: page.keyboard.press(step["key"]),
    "wait": lambda page, url, step: page.wait_for_timeout(int(step["ms"])),
}


def _shot(page, p: dict, device: str, touch: bool, *, n: int, title: str) -> dict:
    """The page as it is now, as the n-th shot of the walk on this device, with what the browser measured on it."""
    file = f"{device}/{n:02d}-{slug(title)}.png"
    page.screenshot(path=str(Path(p["out"]) / file))
    return {
        "device": device,
        "n": n,
        "title": title,
        "file": file,
        "path": urlsplit(page.url).path or "/",  # the screen it shows, for the map
        "measured": measured(page, p, touch),
    }


def _stuck(device: str, step: dict, e: Exception, *, n: int, i: int) -> dict:
    return {
        "device": device,
        "n": n + 1,
        "title": step.get("title", step["do"]),
        "file": "",
        "error": f"Stuck at step {i} ({step['do']}): {str(e).splitlines()[0][:200]}",
    }


def _walk(page, p: dict, device: str, touch: bool) -> list[dict]:
    """The walk's steps on one device, its shots in order; a step that fails ends the walk there."""
    shots, n = [], 0
    for i, step in enumerate(p["steps"], 1):
        try:
            if step["do"] in ACTIONS:
                ACTIONS[step["do"]](page, p["url"], step)
                continue
            n += 1
            shots.append(_shot(page, p, device, touch, n=n, title=step["title"]))
        except Exception as e:
            shots.append(_stuck(device, step, e, n=n, i=i))
            break
    return shots


def capture(plan_file: Path) -> None:
    """Run in the browser by shoot() (under uv with Playwright): the walk on every device, listed in shots.json."""
    from playwright.sync_api import sync_playwright

    p = json.loads(plan_file.read_text())
    out, shots = Path(p["out"]), []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for device, vp in p["devices"].items():
            ctx = device_context(browser, out, device, vp)
            shots += _walk(ctx.new_page(), p, device, vp["touch"])
            ctx.close()
        browser.close()
    (out / "shots.json").write_text(json.dumps(shots, indent=1) + "\n")


def measured(page, p: dict, touch: bool) -> list[dict]:
    """What measure.js finds on the page now, for the checks the rules ask, each with the rule it is for."""
    if not p.get("measure"):
        return []
    try:
        page.add_script_tag(path=p["measure_js"])
        found = page.evaluate("([c, t]) => window.crisspMeasure(c, t)", [[m["check"] for m in p["measure"]], touch])
    except Exception as e:
        return [
            {
                "check": "measure",
                "rule": "",
                "where": None,
                "detail": f"could not measure: {str(e).splitlines()[0][:200]}",
            }
        ]
    rule = {}
    for m in p["measure"]:
        rule.setdefault(m["check"], m["rule"])
    return [{**f, "rule": rule.get(f["check"], "")} for f in found]


if __name__ == "__main__":  # pragma: no cover — run by shoot() under uv with Playwright
    capture(Path(sys.argv[1]))
