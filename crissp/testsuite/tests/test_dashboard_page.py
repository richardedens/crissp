"""F-70, F-71, F-73: what the Tests dashboard's page (dashboard/app.js) shows for a run, rendered by node with a stand-in
for the browser: every element the page asks for keeps the HTML it is given, so a test reads what a person would see."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[2]
DASHBOARD = ENGINE / "testsuite" / "dashboard"
# the page's own scripts, in the order index.html loads them (the data and the shared look come from elsewhere)
SCRIPTS = re.compile(r'<script src="([\w.-]+)"></script>')

STAND_IN = r"""
const values = %(values)s;
const els = {}, handlers = {};
const el = sel => els[sel] ??= { innerHTML: "", textContent: "", value: values[sel] ?? "", checked: false, title: "",
  hidden: false, dataset: {}, open: false, classList: { toggle() {} }, set onclick(f) {}, set oninput(f) {},
  set onchange(f) {}, scrollIntoView() {}, querySelector: s => el(s) };
global.document = { documentElement: { dataset: {} }, hidden: false, querySelector: el, querySelectorAll: () => [],
  getElementById: id => el("#" + id), addEventListener: (kind, f) => { handlers[kind] = f; } };
global.window = { SUITE: %(data)s, addEventListener() {}, scrollTo() {} };
global.location = { hash: %(hash)s };
global.setInterval = () => 0; global.fetch = () => new Promise(() => {}); global.requestAnimationFrame = f => f();
for (const script of %(scripts)s) require(script);
/* a person's clicks and keys: each names what e.target.closest(selector) finds, by selector */
const target = found => ({ closest: sel => found[sel] ?? null });
for (const [kind, found] of %(events)s) {
  handlers[kind](kind === "click" ? { target: target(found), preventDefault() {} } : found);
}
const shown = Object.fromEntries(Object.entries(els).map(([k, v]) => [k, v.innerHTML]));
console.log(JSON.stringify({ ...shown, "@hash": location.hash, "@lightbox": els["#lightbox"]?.hidden ?? null,
  "@caption": els["p"]?.textContent ?? null, "@image": els["img"]?.src ?? null }));
"""


def scripts() -> list[str]:
    page = (DASHBOARD / "index.html").read_text(encoding="utf-8")
    return [str(DASHBOARD / name) for name in SCRIPTS.findall(page)]


def step(key, label, status, log=""):
    return {"key": key, "label": label, "status": status, "seconds": 1, "log": log}


def run_data(**more):
    data = {
        "generatedAt": "2026-11-28 08:00:00",
        "root": "/p/shop",
        "product": "Shop",
        "monogram": "S",
        "steps": [
            step("backend", "CRISSP: the backend's tests (pytest under coverage)", "passed"),
            step("backend-lint", "CRISSP: the backend's lint (ruff)", "failed"),
            step("secrets", "CRISSP: secrets in the git history (gitleaks)", "failed"),
        ],
        "suites": {
            "backend": {
                "label": "CRISSP: the backend's tests (pytest under coverage)",
                "tests": 2,
                "passed": 1,
                "failed": 1,
                "skipped": 0,
                "time": 0.2,
            },
            "deploy": {"label": "Deploy template", "tests": 0, "passed": 0, "failed": 0, "skipped": 0, "time": 0},
        },
        "unitSuites": ["backend", "deploy"],
        "coverageKeys": [],
        "coverage": {},
        "changes": [],
        "gaps": [],
        "gate": None,
        "threats": {"boundaries": []},
        "capabilities": [],
        "journeys": [],
        "screenshots": [],
        "backlog": None,
        "lint": [
            {
                "key": "backend-lint",
                "label": "CRISSP: the backend's lint (ruff)",
                "status": "failed",
                "problems": 3,
                "seconds": 0,
            }
        ],
        "security": [
            {"key": "audit", "label": "CRISSP: CVEs (trivy)", "status": "passed", "blocking": 0, "seconds": 1},
            {
                "key": "secrets",
                "label": "CRISSP: secrets in the git history (gitleaks)",
                "status": "failed",
                "blocking": 1,
                "seconds": 1,
            },
        ],
        "tests": [
            {
                "id": "test_a::test_fine",
                "name": "test_fine",
                "module": "test_a",
                "suite": "backend",
                "status": "passed",
                "doc": "fine",
                "file": "tests/test_a.py",
                "abs": "/p/tests/test_a.py",
                "line": 1,
                "time": 0.1,
            },
            {
                "id": "test_a::test_broken",
                "name": "test_broken",
                "module": "test_a",
                "suite": "backend",
                "status": "failed",
                "doc": "broken",
                "detail": "AssertionError: " + "x" * 400,
                "file": "tests/test_a.py",
                "abs": "/p/tests/test_a.py",
                "line": 9,
                "time": 0.1,
            },
        ],
    }
    data.update(more)
    return data


def render(data: dict, hash_: str = "", events: list | None = None, values: dict | None = None) -> dict:
    """The page opened on `hash_` with `data`; `events` are clicks and keys, `values` what the inputs hold."""
    if not shutil.which("node"):
        pytest.skip("no node on this machine")
    source = STAND_IN % {
        "values": json.dumps(values or {}),
        "data": json.dumps(data),
        "hash": json.dumps(hash_),
        "scripts": json.dumps(scripts()),
        "events": json.dumps(events or []),
    }
    done = subprocess.run(["node", "-e", source], capture_output=True, text=True, timeout=30, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_the_overview_opens_with_the_verdict_and_what_stops_the_release():
    """F-70: the answer first. A red run says it is not ready and links each failed step to its own log."""
    view = render(run_data())["#view"]
    assert view.index("Not ready to release") < view.index("Lint")
    assert "2 of 3 steps failed" in view
    assert 'href="#steps?step=backend-lint"' in view and 'href="#steps?step=secrets"' in view
    assert ">The backend&#39;s lint<" in view  # a name, without the template's "CRISSP: " and the tool in brackets


def test_a_green_run_says_it_is_ready():
    view = render(run_data(steps=[step("backend", "Backend", "passed")], lint=[], security=[]))["#view"]
    assert "Green: ready to release" in view and "All 1 step of the last run passed." in view
    assert "No run yet" in render(run_data(steps=[], lint=[], security=[]))["#view"]


def test_security_has_its_own_tile_and_no_suite_of_zero_tests_is_listed():
    """F-73: the scans are a tile with what each found; the suites table only lists suites that ran tests."""
    view = render(run_data())["#view"]
    assert "Security" in view and "1 finding" in view and "nothing found" in view
    assert "Deploy template" not in view


def test_code_quality_has_a_tile_that_says_whether_the_ratchet_holds():
    """F-142: complexity and duplication on the overview, beside the coverage gate; a regression says how many."""
    held = {
        "ok": True,
        "functions_over": 3,
        "threshold": 15,
        "duplication": {"percent": 1.5},
        "regressions": [],
        "problems": [],
    }
    view = render(run_data(quality=held))["#view"]
    assert "Code quality" in view and "Holds" in view and "3 complex functions (above 15) · 1.5% duplicated" in view
    assert 'data-q="step=quality"' in view
    worse = {**held, "ok": False, "regressions": ["a.py::f grew more complex"]}
    assert "1 regression" in render(run_data(quality=worse))["#view"]
    assert "Not measured" in render(run_data(quality={**held, "problems": ["lizard could not run"]}))["#view"]
    assert "Code quality" not in render(run_data(quality=None))["#view"]


def test_failing_tests_come_first_and_a_long_failure_wraps():
    """F-71: the Tests tab listed failures among 700 passing tests, and one long failure made the table 150,000 px wide."""
    rows = render(run_data(), "#tests")["#rows"]
    assert rows.index("broken") < rows.index("fine")
    assert '<pre class="log wrap">' in rows
    css = (DASHBOARD / "style.css").read_text(encoding="utf-8")
    assert "pre.log.wrap { overflow-wrap: anywhere;" in css


def test_the_changes_without_a_passing_test_can_be_listed_on_their_own():
    change = {
        "title": "T",
        "problem": "p",
        "fix": "f",
        "sources": [],
        "proof": [],
        "screenshots": [],
        "area": "a",
        "version": "1",
    }
    data = run_data(
        changes=[{**change, "id": "ok", "verdict": "passed"}, {**change, "id": "open", "verdict": "missing"}]
    )
    view = render(data)["#view"]
    assert "1 change without a passing test" in view and "Changes by area" not in view  # one area: the tile says it all
    listed = render(data, "#changes?open=1")["#view"]
    assert 'id="c-open"' in listed and 'id="c-ok"' not in listed


def test_a_failed_step_s_log_is_open_and_a_passed_one_folded():
    view = render(run_data(), "#steps?step=backend")["#view"]
    assert 'id="step-backend-lint" open' in view and 'id="step-backend" >' in view


def test_the_lint_rules_a_project_switched_off_are_listed_with_why():
    """F-153: a rule off in crissp/testsuite/lint-exceptions.json is on the Lint tile, with its reason: never silent."""
    off = {
        "rule": "jsx-a11y/no-autofocus",
        "why": "a dialog focuses its first field",
        "by": "Pat",
        "since": "2026-11-28",
    }
    view = render(run_data(lintExceptions={"off": [off], "problems": ["exception 2 lacks why"]}))["#view"]
    assert "1 rule off:" in view and "<code>jsx-a11y/no-autofocus</code>" in view
    assert "a dialog focuses its first field" in view and 'title="Pat, since 2026-11-28"' in view
    assert "exception 2 lacks why" in view
    assert "rule off" not in render(run_data(lintExceptions={"off": [], "problems": []}))["#view"]
    assert "rule off" not in render(run_data())["#view"]  # data from before 0.2.1


# E11-F8-03: every tab and every click pinned, so the page can be split into small parts without a change a person sees
MOVE = {"from": "todo", "to": "doing", "at": "2026-11-20T08:00:00", "commit": "abc1234", "subject": "start"}
SHOP = {
    "file": "app/shop.py",
    "abs": "/p/app/shop.py",
    "percent": 50,
    "linePercent": 60,
    "statements": 10,
    "covered": 6,
    "missing": 4,
    "missingLines": [3, 4, 5, 9],
    "branches": 4,
    "branchesCovered": 2,
    "branchPercent": 50,
    "missingBranches": [[7, -1], [8, 12]],
}
DB = {**SHOP, "file": "app/db.py", "abs": "/p/app/db.py", "percent": 100, "linePercent": 100, "covered": 10}
DB |= {"missing": 0, "missingLines": [], "branches": 0, "missingBranches": []}
CHANGE = {"problem": "p", "fix": "f", "proof": [], "screenshots": [], "version": "1.0", "verdict": "passed"}
PBI = {"id": "E1-F1-01", "title": "Add", "status": "doing", "size": "S", "block": "the block", "ux": "cart#v1"}
PBI |= {"since": "2026-11-20T08:00:00", "moves": [MOVE]}
STEP = {"n": 1, "title": "Open the cart", "text": "t", "see": ["the cart shows 2"]}
STEP |= {"images": [{"crop": {"light": "c-l.png", "dark": "c-d.png"}, "full": {"light": "f-l.png", "dark": "f-d.png"}}]}
STEP |= {
    "actions": [{"n": 1, "kind": "click", "label": "Cart"}, {"n": 2, "kind": "type", "label": "Qty", "value": "2"}]
}
STEP["actions"].append({"n": 3, "kind": "choose", "label": "Size"})
JOURNEY = {"id": "j1", "lang": "en", "title": "Buy", "level": "beginner", "status": "verified", "steps": [STEP]}
JOURNEY |= {"base": "../results/j/", "verified_at": "2026-11-27", "commit": "abc", "intro": "Buy a thing"}
JOURNEY |= {"capabilities": ["cart.add"]}
CAPABILITY = {"group": "api", "groupLabel": "API", "id": "cart.add", "name": "Add to cart", "description": "puts"}
CAPABILITY |= {"tested": "passed", "testCount": 2, "tests": ["t1", "t2"], "documented": "verified", "journeys": ["j1"]}
CAPABILITY |= {"threats": ["T1"], "code": [{"file": "app/shop.py", "start": 4}]}


def coverage_and_gate() -> dict:
    cov = {"percent": 90, "linePercent": 92, "branches": 10, "branchPercent": 80, "full": 1, "files": [SHOP, DB]}
    diff = {"base": "abcdef1234567", "percent": 75, "lines": 4, "covered_lines": 3, "branches": 2}
    diff |= {"covered_branches": 1, "uncovered": [{"file": "app/shop.py", "line": 9, "what": "line"}]}
    diff["files"] = {"app/shop.py": {"lines": 4, "covered_lines": 3, "branches": 2, "covered_branches": 1}}
    gate = {"ok": False, "problems": ["app/shop.py dropped 2%", "x (new and changed code is fully covered)"]}
    gate |= {"raised": ["app/db.py"], "exceptions": [{"file": "app/db.py", "line": 3, "kind": "cover", "reason": ""}]}
    gate |= {"accepted": [{"at": "2026-11-01", "reason": "moved"}], "diff": diff}
    return {"coverageKeys": ["backend"], "coverage": {"backend": cov}, "gate": gate}


def two_changes() -> list:
    found = {"file": "app/shop.py", "abs": "/p/app/shop.py", "line": 4, "symbol": "add", "found": True, "code": "a\nb"}
    lost = {"file": "app/gone.py", "abs": "/p/app/gone.py", "line": 0, "symbol": "gone", "found": False}
    proof = [{"status": "passed", "ref": "test_a", "e2e": False, "tests": ["x", "y"]}]
    proof.append({"status": "passed", "ref": "buy", "e2e": True, "tests": ["z"]})
    cart = {**CHANGE, "id": "c1", "title": "Cart adds", "area": "Cart", "sources": [found, lost], "proof": proof}
    cart |= {"screenshots": ["cart_open.png"], "gaps": ["not on mobile"]}
    pay = {**CHANGE, "id": "c2", "title": "Pay works", "area": "Pay", "sources": [], "verdict": "missing"}
    return [cart, pay]


def a_backlog() -> dict:
    feature = {"id": "E1-F1", "title": "Cart", "status": "doing"}
    feature["pbis"] = [PBI, {"id": "E1-F1-02", "title": "Remove", "status": "done", "block": "", "moves": []}]
    epics = [{"id": "E1", "title": "Shop", "file": "E1-shop.md", "done": False, "features": [feature], "items": []}]
    legacy = {"id": "E2-01", "title": "Legacy", "status": "done", "block": "", "moves": []}
    epics.append({"id": "E2", "title": "Old", "file": "E2-old.md", "done": True, "features": [], "items": [legacy]})
    findings = [{"id": "F-1", "seen": "cart", "observation": "slow", "goes_to": "fixed in 1.0", "file": "FINDINGS.md"}]
    findings.append({"id": "F-2", "seen": "pay", "observation": "odd", "goes_to": "E1-F1-01", "file": "FINDINGS.md"})
    decision = {"id": "D-1", "question": "Which **db**?", "options": "a or b", "recommendation": "a"}
    recent = [{"id": "E1-F1-01", "title": "Add", "from": "todo", "to": "doing", "at": MOVE["at"], "commit": None}]
    return {"epics": epics, "decisions": [decision], "findings": findings, "recent": recent}


def full() -> dict:
    """A run with everything a product can have: coverage and its gate, changes in two areas, E2E, capabilities,
    journeys in two languages, a threat model and a backlog."""
    data = run_data()
    data["tests"].append({**data["tests"][0], "id": "e2e::test_buy", "name": "test_buy", "suite": "e2e"})
    data["suites"]["e2e"] = {"label": "E2E", "tests": 1, "passed": 1, "failed": 0, "skipped": 0, "time": 3}
    threats = [{"id": "T1", "threat": "injection", "note": "n", "control": "escape", "status": "passed"}]
    threats[0]["proof"] = [{"status": "passed", "ref": "test_a::test_fine"}]
    threats.append({"id": "T2", "threat": "x", "control": "y", "status": "untested", "proof": []})
    nl = {**JOURNEY, "lang": "nl", "title": "Kopen", "status": "out-of-date", "failed_at": "step 1", "error": "boom"}
    nl["failure"] = "fail.png"
    pay = {**CAPABILITY, "group": "ui", "groupLabel": "", "id": "cart.pay", "name": "Pay", "description": ""}
    pay |= {"tested": "untested", "testCount": 0, "tests": [], "documented": "missing", "journeys": []}
    pay |= {"threats": [], "code": []}
    more = {**coverage_and_gate(), "changes": two_changes(), "backlog": a_backlog(), "gaps": ["no load test"]}
    more |= {"screenshots": ["cart_open.png"], "capabilities": [CAPABILITY, pay], "journeys": [JOURNEY, nl]}
    more |= {"threats": {"boundaries": [{"id": "B1", "name": "Internet", "threats": threats}]}}
    return {**data, **more}


def test_without_results_the_page_says_how_to_get_them():
    shown = render(None)
    assert "No results yet. Run <code>crissp/check-all.sh</code>" in shown["#view"] and "#tabs" not in shown


def test_the_tabs_are_what_the_product_has():
    tabs = render(full())["#tabs"]
    for name in ("Backlog", "Capabilities", "Journeys", "Threat model", "E2E", "Coverage", "Known gaps"):
        assert f">{name}<" in tabs
    assert (
        'data-k="journeys" aria-selected="false">Journeys<span class="n">1</span>' in tabs
    )  # one journey, 2 languages
    bare = render(run_data())["#tabs"]
    assert "Backlog" not in bare and "Capabilities" not in bare and "Journeys" not in bare and "E2E" not in bare
    assert 'data-k="overview" aria-selected="true"' in bare


def test_the_overview_has_a_tile_for_tests_coverage_changes_the_gate_and_e2e():
    view = render(full())["#view"]
    assert '2<span class="unit">of 3 pass</span>' in view and "1 failing" in view
    assert 'data-go="coverage" data-q="suite=backend"' in view and '92%<span class="unit">of lines</span>' in view
    assert "80% of branches · 1 of 2 files at 100%" in view
    assert "Changed files" in view and "1 Python file changed in these releases" in view
    assert "Changes proven" in view and "1 change without a passing test" in view
    assert "Coverage gate" in view and "2 drops" in view and "changed code 75% covered" in view
    assert "E2E in a browser" in view and "1 screenshot" in view
    assert "Changes by area" in view and 'data-q="area=Cart"' in view and "every change in this area" in view
    assert '<tr class="click" data-go="e2e" data-q="">' in view and 'data-go="tests" data-q="suite=backend"' in view


def test_the_board_shows_the_open_epics_and_their_pbis_and_its_sub_tabs_the_decisions_findings_and_moves():
    """E3-F4-01/AC-1: the board alone on Board; the decisions, findings and moves each on their own sub-tab."""
    view = render(full(), "#board")
    lanes, board = view["#lanes"], view["#view"]
    assert "E1 · Shop" in lanes and "E2 · Old" not in lanes  # a done epic only when chosen
    assert 'href="../ux/#proposal=cart%23v1"' in lanes and '<span class="size">S</span>' in lanes
    assert '<b>E1-F1</b> Cart <span class="muted">1/2</span>' in lanes and "abc1234" in lanes
    assert "waiting for the product owner" in board
    assert "Which <b>db</b>?" not in board and "not fixed yet" not in board and "Moved recently" not in board
    assert "Which <b>db</b>?" in render(full(), "#backlog/decisions")["#view"]
    assert "1 not fixed yet" in render(full(), "#backlog/findings")["#view"]
    moves = render(full(), "#backlog/moves")["#view"]
    assert "Moved recently" in moves and '<b class="st-review">not committed</b>' in moves
    old = render(full(), "#board", values={"#be": "E2"})["#lanes"]
    assert "E2 · Old" in old and "PBIs from before features" in old
    assert render(full(), "#board", values={"#bq": "nothing"})["#lanes"] == '<p class="muted">Nothing matches.</p>'


def test_the_coverage_tab_shows_the_gate_and_per_file_what_is_not_covered():
    view = render(full(), "#coverage?suite=backend", values={"#cs": "backend", "#sort": "low"})
    gate, rows = view["#view"], view["#crows"]
    assert "What dropped" in gate and "app/shop.py dropped 2%" in gate and "fully covered)" not in gate
    assert "since abcdef1234" in gate and "3 of 4 changed line(s) and 1 of 2 branch(es) covered" in gate
    assert "1 file(s) went up this run" in gate and "no reason" in gate and "Accepted drops" in gate
    assert rows.index("app/shop.py") < rows.index("app/db.py")  # the lowest coverage first
    assert ">3–5</a>, <a" in rows and ">9</a>" in rows and "7 → exit" in rows and "8 → 12" in rows
    assert '<span class="badge area">changed</span>' in rows and "2 of 4 open" in rows
    by_file = render(full(), "#coverage", values={"#cs": "backend", "#sort": "file"})["#crows"]
    assert by_file.index("app/db.py") < by_file.index("app/shop.py")
    assert render(full(), "#coverage").get("#crows", "") == ""  # no suite chosen: nothing to list


def test_the_changes_tab_lists_each_change_with_its_source_proof_and_shots():
    view = render(full(), "#changes?area=Cart")["#view"]
    assert 'id="c-c1"' in view and 'id="c-c2"' not in view and "<option selected>Cart</option>" in view
    assert '<span class="ln">4</span>a\n<span class="ln">5</span>b' in view and "symbol not found" in view
    assert 'data-test="e2e:buy"' in view and 'data-test="test_a"' in view and "2 tests" in view
    assert 'data-shot="cart_open.png"' in view and "not on mobile" in view


def test_the_capabilities_tab_counts_and_lists_them_by_kind():
    view = render(full(), "#capabilities")
    assert "Exercised by a test" in view["#view"] and '<option value="api">API</option>' in view["#view"]
    rows = view["#caprows"]
    assert "<b>API</b>" in rows and "<b>ui</b>" in rows and "2 tests" in rows and "not exercised" in rows
    assert 'href="#journeys"' in rows and '<span class="badge area">T1</span>' in rows
    only = render(full(), "#capabilities", values={"#cs2": "untested"})["#caprows"]
    assert "Pay" in only and "Add to cart" not in only


def test_the_journeys_tab_shows_each_journey_per_language_with_its_steps():
    view = render(full(), "#journeys")["#view"]
    assert '<h3 class="level-h">Beginner</h3>' in view and "1 steps · EN + NL" in view
    assert '<div class="v">8</div>' in view  # one shot per language, close-up and full screen, light and dark
    assert "NL: out of date" in view and "failed step 1" in view and 'src="fail.png"' in view
    assert "Click <b>Cart</b>" in view and "Type <b>Qty</b>: <code>2</code>" in view and "Choose <b>Size</b>" in view
    assert 'data-light="../results/j/c-l.png"' in view and 'src="../results/j/c-d.png"' in view
    assert "✓ the cart shows 2" in view and 'data-jlang="nl"' in view
    assert "No journeys recorded yet" in render(run_data(), "#journeys")["#view"]


def test_the_threats_e2e_and_gaps_tabs():
    threats = render(full(), "#threats")["#view"]
    assert "across 1 trust boundaries" in threats and "B1 · Internet" in threats and "not tested yet" in threats
    assert 'data-test="test_a::test_fine"' in threats
    e2e = render(full(), "#e2e")
    assert "<b>buy</b>" in e2e["#rows"] and "<figcaption>cart open</figcaption>" in e2e["#view"]
    gaps = render(full(), "#gaps")["#view"]
    assert "<li>no load test</li>" in gaps and "<b>Cart adds:</b> not on mobile" in gaps


def test_the_tests_tab_can_show_the_tests_of_one_reference():
    rows = render(full(), "#tests?ref=test_a::test_fine")["#rows"]
    assert "fine" in rows and "broken" not in rows and "buy" not in rows  # E2E tests have their own tab


def test_a_click_goes_where_the_tile_or_proof_points():
    go = [["click", {"[data-go]": {"dataset": {"go": "tests", "q": "status=failed"}}}]]
    view = render(full(), events=go)
    assert view["@hash"] == "tests?status=failed" and 'id="rows"' in view["#view"]
    proof = [["click", {"[data-test]": {"dataset": {"test": "test_a::test_fine"}}}]]
    assert render(full(), events=proof)["@hash"] == "tests?ref=test_a%3A%3Atest_fine"
    e2e = [["click", {"[data-test]": {"dataset": {"test": "e2e:buy"}}}]]
    assert render(full(), events=e2e)["@hash"] == "e2e"
    link = [["click", {"[data-go]": {"dataset": {"go": "tests"}}, "a": {}}]]
    assert render(full(), events=link)["@hash"] == ""  # a link inside a tile goes where it links


def test_a_screenshot_opens_in_the_lightbox_and_escape_or_a_click_closes_it():
    shot = ["click", {"[data-shot]": {"dataset": {"shot": "cart_open.png"}, "src": "../results/e2e/shots/x.png"}}]
    opened = render(full(), events=[shot])
    assert opened["@lightbox"] is False and opened["@caption"] == "cart open"
    assert opened["@image"] == "../results/e2e/shots/x.png"
    assert render(full(), events=[shot, ["keydown", {"key": "Escape"}]])["@lightbox"] is True
    assert render(full(), events=[shot, ["keydown", {"key": "Enter"}]])["@lightbox"] is False
    assert render(full(), events=[shot, ["click", {"#lightbox": {}}]])["@lightbox"] is True
    journey = [
        "click",
        {".jshot[data-full-light]": {"dataset": {"fullLight": "l.png", "fullDark": "d.png"}, "alt": "A"}},
    ]
    big = render(full(), events=[journey])
    assert big["@image"] == "d.png" and big["@caption"] == "A" and big["@lightbox"] is False
