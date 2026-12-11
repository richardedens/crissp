"""E11-F8-01: what the browser does in a shoot (ux_shoot.capture) and in a crawl (ux_map.capture), pinned before they
were split: a stand-in for Playwright (no browser) answers with the pages a test gives, keeps every step the page is
asked to take, and fails where a test says."""

import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ux_kit  # noqa: F401 — puts the uxsuite on sys.path

# isort: split
import ux_map
import ux_shoot


class Page:
    def __init__(self, web: "Web", device: str):
        self.web, self.device, self.url = web, device, "about:blank"
        self.keyboard = types.SimpleNamespace(press=lambda key: self.did("press", key))

    def did(self, *step) -> None:
        self.web.done.append((self.device, *step))
        if step in self.web.fails:
            raise RuntimeError(f"{step[1]} failed\nmore lines")

    def goto(self, url: str, **how) -> None:
        self.url = url
        self.did("goto", url.removeprefix(self.web.base))

    def title(self) -> str:
        return f"Title of {self.url.removeprefix(self.web.base)}"

    def screenshot(self, path: str) -> None:
        self.did("shot", Path(path).relative_to(self.web.out).as_posix())

    def eval_on_selector_all(self, selector: str, script: str) -> list[str]:
        return [self.web.base + link for link in self.web.links.get(self.url.removeprefix(self.web.base), [])]

    def get_by_text(self, text: str):
        return types.SimpleNamespace(first=types.SimpleNamespace(click=lambda: self.did("click", text)))

    def locator(self, selector: str):
        return types.SimpleNamespace(
            click=lambda: self.did("click", selector), fill=lambda v: self.did("fill", selector, v)
        )

    def wait_for_timeout(self, ms: int) -> None:
        self.did("wait", ms)

    def add_script_tag(self, path: str) -> None:
        self.did("measure.js", Path(path).name)

    def evaluate(self, script: str, args: list):
        self.did("measure", tuple(args[0]), args[1])
        return [{"check": c, "where": None, "detail": f"{c} on {self.device}"} for c in args[0]]


class Web:
    """The stand-in for Playwright: sync_playwright() → chromium.launch() → new_context(viewport…) → new_page()."""

    def __init__(self, out: Path, base: str = "http://shop.test", links=None, fails=()):
        self.out, self.base, self.links, self.fails, self.done = out, base, links or {}, set(fails), []

    def new_context(self, **how):
        device = "phone" if how["has_touch"] else "laptop"
        self.done.append((device, "context", how["viewport"]["width"], how["is_mobile"], how["reduced_motion"]))
        return types.SimpleNamespace(
            new_page=lambda: Page(self, device), close=lambda: self.done.append((device, "closed"))
        )

    def install(self, monkeypatch) -> None:
        browser = types.SimpleNamespace(
            new_context=self.new_context, close=lambda: self.done.append(("browser closed",))
        )
        pw = types.SimpleNamespace(chromium=types.SimpleNamespace(launch=lambda: browser))

        class Session:
            def __enter__(self):
                return pw

            def __exit__(self, *_):
                return False

        api = types.ModuleType("playwright.sync_api")
        api.sync_playwright = Session
        monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
        monkeypatch.setitem(sys.modules, "playwright.sync_api", api)


STEPS = [
    {"do": "goto", "path": "/"},
    {"do": "click", "text": "Start"},
    {"do": "click", "selector": "#go"},
    {"do": "fill", "selector": "#name", "value": 42},
    {"do": "press", "key": "Enter"},
    {"do": "wait", "ms": "10"},
    {"do": "shot", "title": "The First Screen"},
    {"do": "goto", "path": "/pay?x=1"},
    {"do": "shot", "title": "Pay"},
]


def shoot(tmp_path, monkeypatch, *, fails=(), measure=None) -> tuple[list[dict], list[tuple]]:
    out = tmp_path / "shots"
    web = Web(out, fails=fails)
    web.install(monkeypatch)
    plan = {
        "url": web.base,
        "out": str(out),
        "devices": dict(ux_shoot.VIEWPORTS),
        "steps": STEPS,
        "measure": measure or [],
        "measure_js": str(ux_shoot.HERE / "measure.js"),
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    ux_shoot.capture(tmp_path / "plan.json")
    return json.loads((out / "shots.json").read_text()), web.done


def test_a_shoot_takes_every_step_on_every_device_and_lists_its_shots(tmp_path, monkeypatch):
    shots, done = shoot(tmp_path, monkeypatch)
    laptop = [d[1:] for d in done if d[0] == "laptop"]
    assert laptop == [
        ("context", 1440, False, "reduce"),
        ("goto", "/"),
        ("click", "Start"),
        ("click", "#go"),
        ("fill", "#name", "42"),
        ("press", "Enter"),
        ("wait", 10),
        ("shot", "laptop/01-the-first-screen.png"),
        ("goto", "/pay?x=1"),
        ("shot", "laptop/02-pay.png"),
        ("closed",),
    ]
    assert ("phone", "context", 390, True, "reduce") in done and done[-1] == ("browser closed",)
    assert shots[0] == {
        "device": "laptop",
        "n": 1,
        "title": "The First Screen",
        "file": "laptop/01-the-first-screen.png",
        "path": "/",
        "measured": [],
    }
    assert [(s["device"], s["n"], s["path"]) for s in shots] == [
        ("laptop", 1, "/"),
        ("laptop", 2, "/pay"),
        ("phone", 1, "/"),
        ("phone", 2, "/pay"),
    ]
    assert (tmp_path / "shots" / "laptop").is_dir() and (tmp_path / "shots" / "phone").is_dir()


def test_a_step_that_fails_ends_the_walk_on_that_device(tmp_path, monkeypatch):
    shots, done = shoot(tmp_path, monkeypatch, fails={("click", "#go")})
    assert shots[0] == {
        "device": "laptop",
        "n": 1,
        "title": "click",
        "file": "",
        "error": "Stuck at step 3 (click): #go failed",
    }
    assert [s["device"] for s in shots] == ["laptop", "phone"] and ("laptop", "fill", "#name", "42") not in done
    late, _ = shoot(tmp_path, monkeypatch, fails={("goto", "/pay?x=1")})
    assert late[1]["n"] == 2 and late[1]["title"] == "goto" and late[1]["error"].startswith("Stuck at step 8 (goto)")


def test_a_shot_brings_what_the_browser_measured_with_its_rule(tmp_path, monkeypatch):
    measure = [
        {"check": "overflow", "rule": "06-fit"},
        {"check": "tap-targets", "rule": "08-acc"},
        {"check": "overflow", "rule": "09-other"},
    ]
    shots, done = shoot(tmp_path, monkeypatch, measure=measure)
    assert ("phone", "measure.js", "measure.js") in done
    assert ("phone", "measure", ("overflow", "tap-targets", "overflow"), True) in done
    assert ("laptop", "measure", ("overflow", "tap-targets", "overflow"), False) in done
    assert shots[0]["measured"][:2] == [
        {"check": "overflow", "where": None, "detail": "overflow on laptop", "rule": "06-fit"},
        {"check": "tap-targets", "where": None, "detail": "tap-targets on laptop", "rule": "08-acc"},
    ]
    broken, _ = shoot(tmp_path, monkeypatch, measure=measure, fails={("measure.js", "measure.js")})
    assert broken[0]["measured"] == [
        {"check": "measure", "rule": "", "where": None, "detail": "could not measure: measure.js failed"}
    ]


def crawl(tmp_path, monkeypatch, *, links, fails=(), **given):
    """The crawl of a stand-in site; `given` changes the plan's start, max or devices (by name)."""
    devices = given.pop("devices", ("laptop", "phone"))
    out = tmp_path / "crawl"
    web = Web(out, links=links, fails=fails)
    web.install(monkeypatch)
    plan = {
        "url": web.base,
        "out": str(out),
        "start": ["/"],
        "max": 10,
        "devices": {d: ux_shoot.VIEWPORTS[d] for d in devices},
        **given,
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    ux_map.capture(tmp_path / "plan.json")
    return json.loads((out / "crawl.json").read_text()), web.done


LINKS = {
    "/": ["/orders/1", "/orders/2", "/about", "/logout", "http://elsewhere.test/x"],
    "/orders/1": ["/", "/orders/1/edit"],
    "/about": ["/broken"],
}


def test_the_laptop_finds_the_pages_and_every_other_device_opens_the_same_ones(tmp_path, monkeypatch):
    pages, done = crawl(tmp_path, monkeypatch, links=LINKS, fails={("goto", "/broken")})
    laptop = [(p["path"], p["from"]) for p in pages if p["device"] == "laptop"]
    assert laptop == [
        ("/", None),
        ("/orders/1", "/"),
        ("/about", "/"),
        ("/orders/1/edit", "/orders/1"),
        ("/broken", "/about"),
    ]
    assert [(p["path"], p["from"]) for p in pages if p["device"] == "phone"] == laptop
    assert pages[0] == {
        "path": "/",
        "device": "laptop",
        "from": None,
        "title": "Title of /",
        "file": "laptop/01.png",
        "links": ["/orders/1", "/about"],
    }
    broken = next(p for p in pages if p["path"] == "/broken" and p["device"] == "phone")
    assert broken["error"] == "/broken failed" and broken["file"] == "" and broken["links"] == []
    assert ("phone", "shot", "phone/02.png") in done and done[-1] == ("browser closed",)


def test_the_crawl_stops_at_its_most_pages_per_device(tmp_path, monkeypatch):
    pages, _ = crawl(tmp_path, monkeypatch, links=LINKS, max=2, start=["/", "/about"], devices=("laptop",))
    assert [p["path"] for p in pages] == ["/", "/about"]


@pytest.mark.parametrize("devices", [("phone",), ("laptop", "phone")])
def test_the_first_device_crawls(tmp_path, monkeypatch, devices):
    pages, _ = crawl(tmp_path, monkeypatch, links={"/": ["/a"]}, devices=devices)
    assert [(p["device"], p["path"]) for p in pages][:2] == [(devices[0], "/"), (devices[0], "/a")]
