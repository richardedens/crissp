"""E1-F1-04: what the workers page (dashboard/workers.html and its scripts) shows, rendered by node with a stand-in for
the browser that answers workers.json with the data given: this machine, and per step how its tests are spread over
the workers, what each runs now or ran last, how busy it was and what failed."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

DASHBOARD = Path(__file__).resolve().parents[1] / "dashboard"
SCRIPTS = re.compile(r'<script src="([\w.-]+)"></script>')  # the page's own, as workers.html loads them

STAND_IN = r"""
const els = {};
const el = sel => els[sel] ??= { innerHTML: "", textContent: "" };
global.document = { hidden: false, querySelector: el, querySelectorAll: () => [], addEventListener() {} };
global.window = {};
global.setInterval = () => 0;
global.fetch = async () => ({ ok: %(ok)s, text: async () => %(data)s });
for (const script of %(scripts)s) require(script);
setTimeout(() => console.log(JSON.stringify({ view: els["#view"].innerHTML, stamp: el("#stamp").textContent })), 50);
"""


def shown(data: dict, ok: bool = True) -> dict:
    if not shutil.which("node"):
        pytest.skip("no node on this machine")
    page = (DASHBOARD / "workers.html").read_text(encoding="utf-8")
    source = STAND_IN % {
        "ok": json.dumps(ok),
        "data": json.dumps(json.dumps(data)),
        "scripts": json.dumps([str(DASHBOARD / name) for name in SCRIPTS.findall(page)]),
    }
    done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def lane(worker: str, **more) -> dict:
    found = {"worker": worker, "busy": 30, "done": 4, "failed": 0, "skipped": 0, "now": None, "since": None}
    return found | {"quiet": False, "last": None} | more


def step(**more) -> dict:
    found = {"label": "tools", "status": "running", "workers": 3, "why": "16 CPUs", "collected": 40, "done": 10}
    found |= {"elapsed": 60, "left": 125, "outcomes": {"passed": 9, "failed": 1, "skipped": 0}, "failed": []}
    return found | {"lanes": []} | more


def state(*steps, **more) -> dict:
    machine = {"cpus": 16, "cpu_from": "sysctl", "memory_mb": 32768, "available_mb": None, "memory_from": "vm_stat"}
    found = {"product": "P", "monogram": "P", "now": 1765447200, "machine": machine}
    return found | {"would": {"workers": 1, "why": "one step at a time"}, "steps": list(steps)} | more


def test_the_machine_and_what_a_parallel_step_gets():
    view = shown(state())
    assert '<div class="v">16</div><div class="s">sysctl</div>' in view["view"]
    assert "32.0 GB" in view["view"] and "unknown available · vm_stat" in view["view"]
    assert "1 worker</div>" in view["view"] and "No run yet" in view["view"] and view["stamp"].endswith(" · live")


def test_a_running_step_shows_each_worker_now_or_last_and_how_busy_it_was():
    lanes = [
        lane("gw0", now="tests/test_a.py::test_one", since=95, quiet=True, failed=2),
        lane("gw1", last="tests/test_b.py::Case::test_two", skipped=1, busy=90),
        lane("gw2", done=0),
    ]
    view = shown(state(step(lanes=lanes, failed=["tests/test_a.py::test_x"])))["view"]
    assert (
        "<h2>tools</h2>" in view and '<span class="badge area">running</span>' in view and "3 workers · 16 CPUs" in view
    )
    assert '<i style="width:25%">' in view and "10 of 40 tests · 60 s · about 2 min 5 s left" in view
    assert "<th>Now</th>" in view and '--c:var(--red)"' in view and "1 failed" in view and "0 skipped" not in view
    assert '<b>test_one</b> <span class="muted">tests/test_a.py · 1 min 35 s</span> ' in view
    assert '<span class="badge missing">quiet</span>' in view and '<span class="badge failed">2</span>' in view
    assert "last: Case::test_two · tests/test_b.py" in view and '<span class="badge skipped">1</span>' in view
    assert "nothing yet" in view and '<i style="width:50%">' in view and '<i style="width:100%">' in view
    assert "<summary>1 failed test</summary>" in view and "<li>tests/test_a.py::test_x</li>" in view


def test_a_step_that_ran_says_how_it_ended():
    passed = step(status="passed", collected=0, done=5, left=None, elapsed=45, outcomes={"passed": 5, "failed": 0})
    passed["outcomes"]["skipped"] = 2
    view = shown(state(passed, step(status="stopped", collected=0, left=0.5, elapsed=0, why="")))["view"]
    first, second = view.split('<article class="card step">')[1:]
    assert '<span class="badge passed">passed</span>' in first and '<i style="width:100%">' in first
    assert "5 tests · 45 s</span>" in first and "2 skipped" in first and '--c:var(--green)"' in first
    assert "No test has finished yet." in first and "failed test" not in first
    assert '<span class="badge missing">stopped</span>' in second and "3 workers</span>" in second
    assert "10 tests · 0 s · almost done" in second


def test_a_running_step_without_tests_yet_and_an_unknown_status():
    view = shown(state(step(collected=0, done=0), step(status="odd")))["view"]
    assert '<i style="width:0%">' in view and '<span class="badge ver">odd</span>' in view


def test_without_the_server_the_page_says_how_to_open_it():
    assert "needs the crissp server" in shown({}, ok=False)["view"]
