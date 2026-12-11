"""E11-F5-01: the Complexity page's data (lib/complexity_page.py, /dashboard/complexity.json): the quality gate's
verdict, the ratings per part (lib/complexity_parts.py), the distribution and its trend, every candidate with the scores
the quality step wrote, its tests from the architecture map and the PBI that already takes it (lib/backlog_refs.py), the
treemap's files and the clean paths; read from a seeded project's results, never measured here."""

import json
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import arch_cache
import backlog_refs
import complexity_page
import complexity_parts

ARCH = {"backend": ["app/backend"], "frontend": ["app/frontend"]}
EPIC = """# E1 · Readable code

## E1-F1 · The backend below the limits                               [todo]
Why        shop.py::price 18 is the worst

### E1-F1-01 · price below the limits                                  [todo] [M]
Why        app/backend/shop.py::price 18, cart.ts::total.
Tests      the quality step

### E1-F1-02 · Another                                                  [todo] [S]
Why        shop.py::price again, and app/backend/orders.py::cancel

## E1-F2 · Later
Why        app/frontend/src/cart.ts::render is named by a feature only
"""


def candidate(file, function, ccn, *, nloc=20, over=("ccn",)):
    scores = {"line": 3, "end": 3 + nloc, "ccn": ccn, "cognitive": None, "nloc": nloc, "nesting": None, "params": 1}
    return {"file": file, "function": function, **scores, "over": list(over)}


QUALITY = {
    "date": "2026-12-11",
    "regressions": [],
    "problems": [],
    "distribution": [{"band": "≤10", "functions": 40}, {"band": "16–29", "functions": 2}],
    "candidates": [
        candidate("app/backend/shop.py", "price", 18, nloc=30),
        candidate("app/frontend/src/cart.ts", "total", 16, nloc=10),
    ],
    "sizes": [
        {"file": "app/backend/shop.py", "lines": 100, "worst": 18},
        {"file": "app/backend/db/orders.py", "lines": 300, "worst": 4},
        {"file": "app/frontend/src/cart.ts", "lines": 50, "worst": 16},
        {"file": "tools/x.py", "lines": 0, "worst": 0},
    ],
    "held": {"ccn": 15, "cognitive": 15, "nloc": 60, "nesting": 4, "params": 6},
}
MAP = {
    "backend": {
        "modules": [
            {
                "id": "app/backend/shop.py",
                "tests": ["tests/test_shop.py"],
                "reached": ["tests/test_api.py", "tests/test_shop.py"],
                "functions": [{"name": "Shop.price", "tests": ["tests/test_shop.py::test_price"]}, {"name": "tax"}],
            }
        ]
    },
    "frontend": {"modules": [{"id": "app/frontend/src/cart.ts", "tests": [], "reached": [], "functions": []}]},
}


@pytest.fixture
def shop(tmp_path, monkeypatch):
    (tmp_path / "crissp/backlog").mkdir(parents=True)
    (tmp_path / "crissp/backlog/E1-readable.md").write_text(EPIC)
    (tmp_path / "crissp/testsuite/results").mkdir(parents=True)
    suites = {"product": "Shop", "monogram": "S", "steps": [], "architecture": ARCH}
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps(suites))
    (tmp_path / "crissp/testsuite/clean-paths.json").write_text(json.dumps({"clean": ["app/frontend/src/ui"]}))
    (tmp_path / "crissp/testsuite/results/quality.json").write_text(json.dumps(QUALITY))
    (tmp_path / "crissp/testsuite/results/quality-history.jsonl").write_text(
        '{"at": "2026-12-10T09:00:00", "bands": [41, 3], "candidates": 3}\n'
    )
    monkeypatch.setattr(arch_cache, "load", lambda root: MAP)
    return tmp_path


def test_the_page_shows_the_candidates_with_the_quality_steps_scores_their_tests_and_their_pbi(shop):
    found = complexity_page.state(shop)
    assert (found["product"], found["monogram"], found["quality"], found["date"]) == ("Shop", "S", True, "2026-12-11")
    price, total = found["candidates"]
    assert {k: price[k] for k in ("ccn", "nloc", "over", "line")} == {"ccn": 18, "nloc": 30, "over": ["ccn"], "line": 3}
    assert (price["part"], price["language"], price["pbi"]) == ("backend", "Python", "E1-F1-01")
    assert price["tests"] == ["tests/test_shop.py::test_price"] and price["reached"] == 2  # the function's own tests
    assert price["plan"] == "crissp: plan a rewrite of app/backend/shop.py::price"
    assert (total["part"], total["language"], total["pbi"], total["tests"]) == (
        "frontend",
        "TypeScript",
        "E1-F1-01",
        [],
    )
    assert found["distribution"] == QUALITY["distribution"] and found["held"] == QUALITY["held"]
    assert found["trend"] == [{"at": "2026-12-10T09:00:00", "bands": [41, 3], "candidates": 3}]
    assert found["clean"] == ["app/frontend/src/ui"]
    assert found["files"][3] == {"file": "tools/x.py", "lines": 0, "worst": 0, "part": "other", "language": "Python"}
    assert found["verdict"] == {"ok": True, "new": [], "grown": [], "problems": []}


def test_the_ratings_are_sonars_by_the_share_of_code_over_the_limits_per_part_and_folder(shop):
    parts = {p["name"]: p for p in complexity_page.state(shop)["parts"]}
    assert list(parts) == ["backend", "frontend", "app/backend", "app/backend/db", "app/frontend/src", "tools"]
    assert parts["backend"] == {
        "name": "backend",
        "kind": "part",
        "files": 2,
        "lines": 400,
        "over": 30,
        "share": 7.5,
        "rating": "B",
    }
    assert (parts["app/backend"]["share"], parts["app/backend"]["rating"]) == (30.0, "D")
    assert (parts["frontend"]["share"], parts["frontend"]["rating"]) == (20.0, "C")
    assert (parts["tools"]["share"], parts["tools"]["rating"], parts["app/backend/db"]["rating"]) == (0.0, "A", "A")
    assert [complexity_parts.rating(s) for s in (5, 5.1, 10.1, 20.1, 50.1)] == ["A", "B", "C", "D", "E"]
    assert complexity_parts.language("a/b.rb") == "Other" and complexity_parts.part("app/backend", ARCH) == "backend"


def test_the_gate_says_new_code_over_a_limit_and_legacy_that_grew_apart(shop):
    quality = {
        **QUALITY,
        "regressions": [
            "app/x.py::f is new and too complex: cyclomatic complexity 16 (at most 15)",
            "app/y.py::g grew more complex: cyclomatic complexity 30, was 20",
            "more duplicated lines: 12, was 10",
        ],
        "problems": ["lizard could not run"],
    }
    (shop / "crissp/testsuite/results/quality.json").write_text(json.dumps(quality))
    verdict = complexity_page.state(shop)["verdict"]
    assert not verdict["ok"] and verdict["new"] == [quality["regressions"][0]]
    assert verdict["grown"] == quality["regressions"][1:] and verdict["problems"] == ["lizard could not run"]


def test_before_the_quality_step_ran_the_page_says_so_and_a_broken_suites_json_still_answers(shop):
    (shop / "crissp/testsuite/results/quality.json").write_text("{not json")
    (shop / "crissp/testsuite/suites.json").write_text('{"steps": "wrong"}')
    found = complexity_page.state(shop)
    assert found["quality"] is False and "candidates" not in found
    assert found["product"] == shop.name and found["clean"] == ["app/frontend/src/ui"]
    (shop / "crissp/testsuite/results/quality.json").write_text(json.dumps({"ok": True}))  # from before E11-F5-01
    assert complexity_page.state(shop)["quality"] is False


def test_without_a_map_a_candidate_has_no_tests(shop, monkeypatch):
    monkeypatch.setattr(arch_cache, "load", lambda root: None)
    price = complexity_page.state(shop)["candidates"][0]
    assert (price["tests"], price["reached"]) == ([], 0)


def test_a_pbi_takes_the_functions_its_text_names_by_path_or_by_file_name():
    found = backlog_refs.refs(EPIC)
    assert found == {
        "app/backend/shop.py::price": "E1-F1-01",
        "cart.ts::total": "E1-F1-01",
        "shop.py::price": "E1-F1-02",
        "app/backend/orders.py::cancel": "E1-F1-02",
    }  # a feature's own text (E1-F1, E1-F2) is no PBI
    assert backlog_refs.pbi_of("app/backend/shop.py", "price", found) == "E1-F1-01"
    assert backlog_refs.pbi_of("lib/shop.py", "price", found) == "E1-F1-02"  # by the file's name
    assert backlog_refs.pbi_of("app/backend/shop.py", "tax", found) is None
