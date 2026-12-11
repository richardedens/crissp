"""E11-F7-02: the frontend's calls matched to the backend's endpoints (lib/architecture.py): each call to its endpoint
(/items/${id} ↔ /items/{item_id}), a call to a missing endpoint and an endpoint no screen calls as findings, and the
flow of each screen: what it reaches, down to the endpoints. The seeded shop backend and React app of the backend's and
the frontend's tests together."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
LIB = HERE.parent / "lib"
sys.path.insert(0, str(LIB))


def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


architecture = load(LIB / "architecture.py", "architecture_links_under_test")
backend_tests = load(HERE / "test_architecture_backend.py", "backend_seed")
frontend_tests = load(HERE / "test_architecture_frontend.py", "frontend_seed")
SRC = frontend_tests.SRC
CONF = {"backend": ["app/backend"], "frontend": ["app/frontend"], "tests": [], "layers": [], "exclude": []}


@pytest.fixture
def shop(tmp_path):
    backend_tests.seed(tmp_path, backend_tests.SHOP)
    frontend_tests.seed(tmp_path, frontend_tests.APP)
    return architecture.build(tmp_path, CONF)


def test_each_call_has_its_endpoint_and_each_endpoint_its_callers(shop):
    calls = {(c["module"].removeprefix(SRC), c["method"], c["path"]): c["endpoint"] for c in shop["frontend"]["calls"]}
    assert calls[("pages/ItemPage.tsx", "GET", "/api/items/{}")] == "GET /api/items/{item_id}"
    assert calls[("api/client.ts", "PUT", "/api/items/{}/tags")] == "PUT /api/items/{item_id}/tags"
    assert calls[("api/client.ts", "ANY", "/api/items")] == "GET /api/items"
    assert calls[("api/legacy.js", "GET", "/health")] == "GET /health"
    assert calls[("pages/ItemPage.tsx", "POST", "/api/reviews")] is None
    endpoints = {e["id"]: e for e in shop["backend"]["endpoints"]}
    assert endpoints["GET /api/items"]["callers"] == [SRC + "api/client.ts", SRC + "api/legacy.js"]
    assert endpoints["PATCH /api/items/{item_id}/tags"]["callers"] == []


def test_a_call_to_a_missing_endpoint_and_an_unused_endpoint_are_findings(shop):
    found = {(f["kind"], tuple(f["parts"]), f["what"]) for f in shop["findings"]}
    assert (
        "unmatched-call",
        (SRC + "pages/ItemPage.tsx", "POST /api/reviews"),
        "POST /api/reviews matches no endpoint of the backend",
    ) in found
    unused = [f for f in shop["findings"] if f["kind"] == "unused-endpoint"]
    assert [f["parts"] for f in unused] == [["app/backend/shop/routes/items.py", "PATCH /api/items/{item_id}/tags"]]
    assert unused[0]["what"] == "PATCH /api/items/{item_id}/tags: no part of the frontend calls it"


def test_every_screen_is_drawn_down_to_its_endpoints(shop):
    flows = {f["route"]: f for f in shop["flows"]}
    home = flows["/"]
    assert home["screen"] == SRC + "pages/ItemsPage.tsx"
    assert home["modules"] == [
        SRC + p
        for p in (
            "api/client.ts",
            "components/Button.jsx",
            "components/ItemList.tsx",
            "hooks/useItems.ts",
            "pages/ItemsPage.tsx",
            "types.ts",
        )
    ]
    assert home["calls"] == ["GET /api/items"] and home["endpoints"] == ["GET /api/items"]  # only what it imports
    one = flows["/items/:id"]
    assert one["calls"] == ["GET /api/items/{}", "POST /api/reviews"] and one["endpoints"] == [
        "GET /api/items/{item_id}"
    ]


def test_without_a_frontend_no_endpoint_is_unused(tmp_path):
    backend_tests.seed(tmp_path, backend_tests.SHOP)
    found = architecture.build(tmp_path, CONF)
    assert not [f for f in found["findings"] if f["kind"] == "unused-endpoint"] and found["flows"] == []


def test_the_command_line_maps_the_frontend_too(tmp_path, capsys, monkeypatch):
    backend_tests.seed(tmp_path, backend_tests.SHOP)
    frontend_tests.seed(tmp_path, frontend_tests.APP, base="web/src/")
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": []}))
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert architecture.main(["architecture.py", "--frontend", "web"]) == 0
    out = capsys.readouterr().out
    assert "frontend: 12 modules, 4 routes, 8 calls (1 matching no endpoint)" in out
    written = json.loads((tmp_path / "crissp/testsuite/results/architecture.json").read_text())
    assert set(written) == {"version", "backend", "frontend", "flows", "tests", "findings", "problems"}
