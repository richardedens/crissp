"""E11-F7-04: the Architecture page's data (lib/architecture_page.py, /dashboard/architecture.json): the map of the
commit (lib/arch_cache.py, built without hand work on a seeded FastAPI and React app) and, per file, its worst
complexity and the functions over the limits the quality step found, for the page's details and its link to
/complexity."""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import arch_cache
import architecture_page
from test_arch_cache import seeded

QUALITY = {
    "candidates": [
        {
            "file": "app/backend/shop/main.py",
            "function": "health",
            "line": 9,
            "ccn": 18,
            "cognitive": 3,
            "over": ["ccn"],
        }
    ],
    "sizes": [{"file": "app/backend/shop/main.py", "lines": 12, "worst": 18}],
}


def test_the_page_gets_the_map_of_the_commit_and_the_complexity_per_file(tmp_path):
    root = seeded(tmp_path)
    results = root / "crissp/testsuite/results"
    results.mkdir(parents=True)
    (results / "quality.json").write_text(json.dumps(QUALITY))
    found = architecture_page.state(root)
    assert (found["product"], found["monogram"]) == ("Shop", "S")
    assert "GET /health" in {e["id"] for e in found["map"]["backend"]["endpoints"]}
    assert found["map"]["flows"] and found["map"]["commit"] == arch_cache.head(root)
    assert found["complexity"] == {
        "worst": {"app/backend/shop/main.py": 18},
        "over": {"app/backend/shop/main.py": [QUALITY["candidates"][0]]},
    }


def test_without_a_map_or_a_quality_run_the_page_still_answers(tmp_path, monkeypatch):
    monkeypatch.setattr(arch_cache, "load", lambda root: None)
    found = architecture_page.state(tmp_path)
    assert found["map"] is None and found["complexity"] == {"worst": {}, "over": {}}
    assert found["product"] == tmp_path.name
