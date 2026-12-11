"""The architecture map, cached per commit (E11-F7-04): the pages that read results/architecture.json (Architecture and
Complexity) have lib/architecture.py build it again when it is missing, not readable, or of another commit than HEAD;
the map keeps the commit it was built on (commit). Between commits the map is read as it is, so a page never waits for
a build it already has. Without git the map is built once.

    load(root)    the map (lib/architecture.py's shape, and its commit), built first when it is not current; None when
                  suites.json cannot be read
"""

import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import architecture
import project


def head(root: Path) -> str:
    """The HEAD commit; empty without git or a commit."""
    done = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else ""


def _current(path: Path, commit: str) -> dict | None:
    """The map on disk when it was built on this commit and is readable."""
    try:
        found = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    return found if found.get("commit") == commit else None


def build(root: Path, path: Path, commit: str) -> dict | None:
    try:
        conf = project.load(root)["architecture"]
    except project.ConfigError:
        return None
    found = {**architecture.build(root, conf), "commit": commit}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(found, indent=1) + "\n")
    return found


def load(root: Path) -> dict | None:
    path, commit = project.results(root) / "architecture.json", head(root)
    return _current(path, commit) or build(root, path, commit)
