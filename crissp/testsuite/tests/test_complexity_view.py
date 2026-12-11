"""E11-F5-01: what the Complexity page (dashboard/complexity.html and its cx-*.js) shows, run by node with the UX suite's
stand-in for the browser (crissp/uxsuite/tests/page_kit.py): the quality gate, the ratings, the candidates with their
scores, tests and PBI or "Plan a rewrite", the filters per part and language, the distribution and its trend, the
treemap and the clean paths; before the quality step ran, and without the server, it says what to do."""

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "dashboard" / "complexity.html"
sys.path.insert(0, str(HERE.parents[1] / "uxsuite" / "tests"))
from page_kit import run, text

HELD = {"ccn": 15, "cognitive": 15, "nloc": 60, "nesting": 4, "params": 6}


def candidate(file, function, ccn, **more):
    found = {"file": file, "function": function, "line": 7, "end": 90, "ccn": ccn, "cognitive": None, "nloc": 20}
    found |= {"nesting": None, "params": 1, "over": ["ccn"], "tests": [], "reached": 0, "pbi": None}
    found |= {"plan": f"crissp: plan a rewrite of {file}::{function}", "part": "backend", "language": "Python"}
    return found | more


STATE = {
    "product": "Shop",
    "monogram": "S",
    "quality": True,
    "date": "2026-12-11",
    "verdict": {
        "ok": False,
        "new": ["app/x.py::f is new and too complex: 16 (at most 15)"],
        "grown": [],
        "problems": [],
    },
    "parts": [
        {"name": "backend", "kind": "part", "files": 2, "lines": 400, "over": 30, "share": 7.5, "rating": "B"},
        {"name": "frontend", "kind": "part", "files": 1, "lines": 50, "over": 40, "share": 80.0, "rating": "E"},
        {"name": "app/backend", "kind": "folder", "files": 1, "lines": 100, "over": 30, "share": 30.0, "rating": "D"},
        {"name": "app/web", "kind": "folder", "files": 1, "lines": 50, "over": 40, "share": 80.0, "rating": "E"},
    ],
    "distribution": [
        {"band": "≤10", "functions": 40},
        {"band": "11–15", "functions": 3},
        {"band": "16–29", "functions": 1},
        {"band": "30–49", "functions": 1},
        {"band": "50–99", "functions": 0},
        {"band": "100+", "functions": 0},
    ],
    "trend": [
        {"at": "2026-12-10T09:00:00", "commit": "abc", "bands": [40, 3, 2, 1, 0, 0], "candidates": 3},
        {"at": "2026-12-11T09:00:00", "commit": "def", "bands": [40, 3, 1, 1, 0, 0], "candidates": 2},
    ],
    "candidates": [
        candidate(
            "app/web/cart.ts",
            "render",
            40,
            part="frontend",
            language="TypeScript",
            nloc=80,
            over=["ccn", "nloc"],
            pbi="E1-F1-01",
        ),
        candidate(
            "app/backend/shop.py",
            "price",
            18,
            cognitive=22,
            nesting=3,
            over=["ccn", "cognitive"],
            tests=["tests/test_shop.py::test_price"],
            reached=4,
        ),
    ],
    "files": [
        {"file": "app/backend/shop.py", "lines": 100, "worst": 18, "part": "backend", "language": "Python"},
        {"file": "app/backend/db.py", "lines": 300, "worst": 4, "part": "backend", "language": "Python"},
        {"file": "app/web/cart.ts", "lines": 50, "worst": 40, "part": "frontend", "language": "TypeScript"},
        {"file": "app/web/empty.ts", "lines": 0, "worst": 0, "part": "frontend", "language": "TypeScript"},
    ],
    "clean": ["app/backend/db"],
    "held": HELD,
}


def opened(state=STATE, script="keep('open');"):
    return run(state, script, web=PAGE)


def test_the_page_shows_the_gate_the_ratings_and_every_candidate_with_its_scores_tests_and_pbi():
    (out,) = opened()
    view, said = out["view"], text(out["view"])
    assert out["stamp"] == "2026-12-11 · 2 candidates · live"
    assert "Quality gate Failed" in said and "New code within the limits failed" in said
    assert "Legacy not grown passed" in said and "app/x.py::f is new and too complex" in said
    assert 'class="grade g-B"' in view and "backend 7.5% over the limits · 30 lines of 400 · 2 files" in said
    assert "Ratings of 2 folders, the worst app/web" in said
    assert said.index("render") < said.index("price")  # the worst first, as the quality step sorted them
    assert '<b class="over" title="over the limit of 15">▲ 40</b>' in view
    assert '<b class="over" title="over the limit of 60">▲ 80</b>' in view and "▲ 22" in view
    assert view.count('title="measured in Python only">—</td>') == 2  # TypeScript: no cognitive, no nesting
    assert "1 test reached by 4 tests" in said and "no test of its own" in said
    assert '<a class="pbi" href="/dashboard/#board?q=E1-F1-01">E1-F1-01</a>' in view
    assert view.count(">Plan a rewrite</button>") == 1 and "crissp: plan a rewrite" not in view  # shown on a click


def test_the_distribution_its_trend_the_treemap_and_the_clean_paths():
    (out,) = opened()
    view, said = out["view"], text(out["view"])
    assert "≤10 40 11–15 3 16–29 1 30–49 1" in said and "the limit is 15" in said
    assert (
        "Candidates 3 → 2 over 2 runs" in said and view.count("<rect class=") == 4
    )  # the bands above 15 that hold functions, per run
    assert "3 files by size and worst score" in view  # a file without code has no room
    assert "app/web/cart.ts: 50 code lines, worst complexity 40" in view and '<g class="t-d">' in view
    assert '<li class="chip">app/backend/db</li>' in view


def test_plan_a_rewrite_shows_the_command_to_copy_and_a_second_click_folds_it():
    script = """
    await click('button[data-plan="1"]'); keep('plan');
    await click('button[data-copy]'); keep('copied');
    await click('button[data-plan="1"]'); keep('folded');
    """
    planned, copied, folded = opened(script=script)
    assert "<code>crissp: plan a rewrite of app/backend/shop.py::price</code>" in planned["view"]
    assert 'data-copy="crissp: plan a rewrite of app/backend/shop.py::price"' in planned["view"]
    assert copied["view"] == planned["view"]  # copied in place: nothing moves
    assert "crissp: plan a rewrite" not in folded["view"]


def test_the_filters_per_part_and_language_and_a_folder_from_its_rating():
    script = """
    await change('select[data-filter="part"]', 'frontend'); keep('frontend');
    await change('select[data-filter="part"]', ''); await change('select[data-filter="language"]', 'Python'); keep('python');
    await change('select[data-filter="language"]', ''); await click('button[data-part="app/backend"]'); keep('folder');
    await change('select[data-filter="language"]', 'Go'); keep('none');
    """
    frontend, python, folder, none = opened(script=script)
    assert "render" in text(frontend["view"]) and "price" not in text(frontend["view"])
    assert "1 file by size" in frontend["view"]  # its file without code has no room
    assert '<option value="frontend" selected>' in frontend["view"]
    assert "price" in text(python["view"]) and "render" not in text(python["view"])
    assert "price" in text(folder["view"]) and '<option value="app/backend" selected>' in folder["view"]
    assert "Nothing over the limits here." in none["view"]


def test_before_the_quality_step_ran_and_without_the_server_the_page_says_what_to_do():
    (out,) = opened({"product": "Shop", "monogram": "S", "quality": False, "clean": [], "trend": []})
    assert "Run crissp check" in text(out["view"]) and out["stamp"] == "not measured yet · live"
    (out,) = opened({"__down": True})
    assert "crissp dashboard" in text(out["view"]) and "/complexity" in out["view"]


def test_a_trend_without_runs_and_a_part_without_folders():
    state = {**STATE, "trend": [], "parts": STATE["parts"][:2], "clean": []}
    (out,) = opened(state)
    said = text(out["view"])
    assert "No run in the trend yet" in said and "Ratings of" not in said and "No clean path yet." in said


def test_a_part_the_architecture_page_links_opens_filtered():  # E11-F7-04
    (out,) = run(STATE, "keep('open');", hash_="#part=app%2Fweb", web=PAGE)
    assert '<option value="app/web" selected>' in out["view"] and "price" not in text(out["view"])
