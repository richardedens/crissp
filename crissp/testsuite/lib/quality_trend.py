"""The trend of the Complexity page (E11-F5-01): every run of the quality step adds one line to
results/quality-history.jsonl, the newest last:

    {at, commit, functions, bands: [functions per band, lib/quality_map.py BANDS], candidates, ok}

Only the newest KEEP runs are kept; a line that is not JSON is passed over. Standard library only.
"""

import datetime
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project

KEEP = 200
NAME = "quality-history.jsonl"


def head(root: Path) -> str:
    """The commit the run measured, short; empty without git."""
    done = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=False
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def entry(report: dict, at: str, commit: str) -> dict:
    return {
        "at": at,
        "commit": commit,
        "functions": report["functions"],
        "bands": [b["functions"] for b in report["distribution"]],
        "candidates": len(report["candidates"]),
        "ok": report["ok"],
    }


def _read(path: Path) -> list[dict]:
    runs = []
    for line in path.read_text().splitlines() if path.is_file() else []:
        try:
            runs.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return runs


def trend(root: Path) -> list[dict]:
    """The runs, oldest first."""
    return _read(project.results(root) / NAME)


def record(root: Path, report: dict, at: str | None = None) -> None:
    """Add this run of the quality step."""
    at = at or datetime.datetime.now().isoformat(timespec="seconds")
    path = project.results(root) / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    runs = [*_read(path), entry(report, at, head(root))][-KEEP:]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in runs))
