"""E11-F5-01: the trend of the Complexity page (lib/quality_trend.py): every run of the quality step adds its
distribution, its candidates and its commit to results/quality-history.jsonl, the newest last, so the trend moves after a
run; a line that is not JSON is passed over, and only the newest runs are kept."""

import json
import sys
from pathlib import Path

from gitrepo import git

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import quality_trend


def report(over: int, ok: bool = True) -> dict:
    bands = [{"band": b, "functions": n} for b, n in (("≤10", 90), ("11–15", 5), ("16–29", over))]
    return {"functions": 95 + over, "distribution": bands, "candidates": [{}] * over, "ok": ok}


def test_each_run_adds_its_distribution_and_commit_newest_last(tmp_path):
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "one")
    head = git(tmp_path, "rev-parse", "--short", "HEAD").strip()
    assert quality_trend.trend(tmp_path) == []  # no run yet
    quality_trend.record(tmp_path, report(3), at="2026-12-10T09:00:00")
    quality_trend.record(tmp_path, report(1, ok=False), at="2026-12-11T09:00:00")
    assert quality_trend.trend(tmp_path) == [
        {
            "at": "2026-12-10T09:00:00",
            "commit": head,
            "functions": 98,
            "bands": [90, 5, 3],
            "candidates": 3,
            "ok": True,
        },
        {
            "at": "2026-12-11T09:00:00",
            "commit": head,
            "functions": 96,
            "bands": [90, 5, 1],
            "candidates": 1,
            "ok": False,
        },
    ]


def test_without_git_the_commit_is_empty_a_broken_line_is_passed_over_and_only_the_newest_are_kept(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(quality_trend, "KEEP", 2)
    quality_trend.record(tmp_path, report(4))
    history = tmp_path / "crissp/testsuite/results/quality-history.jsonl"
    history.write_text(history.read_text() + "not json\n")
    quality_trend.record(tmp_path, report(3))
    quality_trend.record(tmp_path, report(2))
    runs = quality_trend.trend(tmp_path)
    assert [r["candidates"] for r in runs] == [3, 2] and runs[0]["commit"] == ""
    assert runs[0]["at"][:4].isdigit()  # now, when no time is given
    assert len(history.read_text().splitlines()) == 2
    assert json.loads(history.read_text().splitlines()[0])["candidates"] == 3
