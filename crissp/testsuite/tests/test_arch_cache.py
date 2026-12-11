"""E11-F7-04: the architecture map cached per commit (lib/arch_cache.py): a seeded small app (a FastAPI backend and a
React frontend) is mapped without hand work the first time a page asks, read as it is while HEAD stays, and mapped again
after the next commit, so a new endpoint appears; a broken map is built again, a broken suites.json maps nothing."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from gitrepo import git

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "lib"))
import arch_cache


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


backend_tests = load(HERE / "test_architecture_backend.py", "backend_seed_for_the_cache")
frontend_tests = load(HERE / "test_architecture_frontend.py", "frontend_seed_for_the_cache")
NEW = '\n\n@router.post("/{order_id}/refund")\ndef refund(order_id: int):\n    return None\n'


def seeded(root: Path) -> Path:
    """The shop backend and React app of the architecture map's tests, committed in a git repository."""
    backend_tests.seed(root, backend_tests.SHOP)
    frontend_tests.seed(root, frontend_tests.APP)
    (root / "crissp/testsuite").mkdir(parents=True)
    (root / "crissp/testsuite/suites.json").write_text(json.dumps({"product": "Shop", "steps": []}))
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "the shop")
    return root


@pytest.fixture
def shop(tmp_path):
    return seeded(tmp_path)


def endpoints(found: dict) -> set[str]:
    return {e["id"] for e in found["backend"]["endpoints"]}


def test_the_map_is_built_once_per_commit_and_a_new_endpoint_appears_after_the_next(shop, monkeypatch):
    first = arch_cache.load(shop)
    assert first["commit"] == git(shop, "rev-parse", "HEAD").strip()
    assert "GET /api/items" in endpoints(first) and first["frontend"]["routes"]
    assert json.loads((shop / "crissp/testsuite/results/architecture.json").read_text()) == first
    built = []
    real = arch_cache.architecture.build
    monkeypatch.setattr(arch_cache.architecture, "build", lambda r, c: built.append(1) or real(r, c))
    assert arch_cache.load(shop) == first and built == []  # the same commit: read as it is
    orders = shop / "app/backend/shop/routes/orders.py"
    orders.write_text(orders.read_text() + NEW)
    git(shop, "commit", "-qam", "refunds")
    assert "POST /api/orders/{order_id}/refund" in endpoints(arch_cache.load(shop)) and built == [1]


def test_a_broken_map_is_built_again_and_a_broken_suites_json_maps_nothing(shop):
    results = shop / "crissp/testsuite/results"
    results.mkdir(parents=True)
    (results / "architecture.json").write_text("{not json")
    assert "GET /health" in endpoints(arch_cache.load(shop))
    (results / "architecture.json").unlink()
    (shop / "crissp/testsuite/suites.json").write_text('{"steps": "wrong"}')
    assert arch_cache.load(shop) is None


def test_without_git_the_map_is_built_once(tmp_path):
    backend_tests.seed(tmp_path, backend_tests.SHOP)
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text('{"steps": []}')
    assert arch_cache.head(tmp_path) == ""
    assert arch_cache.load(tmp_path)["commit"] == ""
    assert "GET /health" in endpoints(arch_cache.load(tmp_path))
