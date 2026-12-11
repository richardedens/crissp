"""E11-F7-03: the tests on the map (lib/arch_tests.py): each module, endpoint, screen and component gets the tests that
reach it, from the coverage per test (pytest contexts) when it is there, else from the tests' imports, the files they
name, the endpoints they call and the screens they visit; an untested part and a complex part with few tests are
findings. On the seeded shop backend and React app of the backend's and the frontend's tests."""

import json
import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

TESTS_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_HERE.parent / "lib"))


def run(path: Path) -> SimpleNamespace:
    """A file's names, run apart from the ones it is run as here (its __main__ is not run)."""
    return SimpleNamespace(**runpy.run_path(str(path), run_name=f"{path.stem}_for_the_tests_on_the_map"))


architecture = run(TESTS_HERE.parent / "lib" / "architecture.py")
backend_tests = run(TESTS_HERE / "test_architecture_backend.py")
frontend_tests = run(TESTS_HERE / "test_architecture_frontend.py")
SRC = frontend_tests.SRC
SHOP = "app/backend/shop/"
TESTS = "app/backend/tests/"
CONF = {"backend": ["app/backend"], "frontend": ["app/frontend"], "tests": ["checks"], "layers": [], "exclude": []}
BACKEND_TESTS = {
    "tests/test_items.py": """
from fastapi.testclient import TestClient
from shop.main import app

client = TestClient(app)
client.get("/health")  # not in a test: no test reaches it


def test_list():
    assert client.get("/api/items").status_code == 200


def test_one():
    assert client.get(f"/api/items/{7}?full=1").status_code == 200


class TestTags:
    def test_tag(self):
        client.put("https://testserver/api/items/3/tags")
        client.get(path)
        client.get("relative")


def helper():
    client.delete("/api/orders/1")
""",
    "tests/test_service.py": """
from shop.services import item_service, pricing

SCRIPT = "shop/repositories/item_repo.py"
OTHER = "nowhere.py"


def test_all():
    assert item_service.all_items() == []
""",
    "tests/conftest.py": "import shop.legacy.helpers\n",
    "tests/broken_test.py": "def test_(:\n",
    "shop/services/pricing.py": """
def price(a, b, c, d):
    total = 0
    for x in a:
        if x:
            for y in b:
                if y and c:
                    if d:
                        total += 1
                    elif c:
                        total -= 1
                    else:
                        total = 0
    return total
""",
}
FRONTEND_TESTS = {
    "e2e/items.spec.ts": """
import { test } from "@playwright/test";

test("one item", async ({ page, request }) => {
  await page.goto("http://localhost:5173/items/7");
  await page.goto(somewhere);
  await request.delete("/api/orders/1");
  await request.get("/nothing/here");
});
""",
}


def seed(root: Path) -> Path:
    backend_tests.seed(root, backend_tests.SHOP)
    backend_tests.seed(root, BACKEND_TESTS)
    frontend_tests.seed(root, frontend_tests.APP)
    frontend_tests.seed(root, FRONTEND_TESTS, base="app/frontend/")
    frontend_tests.seed(root, {"test_outside.py": "import shop.domain.price\n"}, base="checks/")
    return root


@pytest.fixture
def shop(tmp_path):
    return architecture.build(seed(tmp_path), CONF)


def by_id(items):
    return {m["id"]: m for m in items}


def test_without_coverage_the_tests_come_from_imports_named_files_and_calls(shop):
    assert shop["tests"]["source"] == "imports"
    assert shop["tests"]["files"] == [
        "app/backend/tests/broken_test.py",
        "app/backend/tests/test_items.py",
        "app/backend/tests/test_service.py",
        "app/frontend/e2e/items.spec.ts",
        "app/frontend/src/__tests__/ItemsPage.test.tsx",
        "checks/test_outside.py",
    ]
    modules = by_id(shop["backend"]["modules"])
    assert modules[SHOP + "main.py"]["tests"] == [TESTS + "test_items.py"]
    assert modules[SHOP + "routes/items.py"]["tests"] == [
        TESTS + "test_items.py::TestTags::test_tag",
        TESTS + "test_items.py::test_list",
        TESTS + "test_items.py::test_one",
    ]  # through the endpoints they call
    assert modules[SHOP + "routes/orders.py"]["tests"] == ["app/frontend/e2e/items.spec.ts"]
    assert modules[SHOP + "repositories/item_repo.py"]["tests"] == [TESTS + "test_service.py"]  # it names the file
    assert modules[SHOP + "domain/price.py"]["tests"] == ["checks/test_outside.py"]
    assert modules[SHOP + "domain/item.py"]["tests"] == [] and modules[SHOP + "domain/item.py"]["reached"] == [
        TESTS + "test_items.py",
        TESTS + "test_items.py::TestTags::test_tag",
        TESTS + "test_items.py::test_list",
        TESTS + "test_items.py::test_one",
        TESTS + "test_service.py",
        "checks/test_outside.py",
    ]  # through what imports it


def test_each_endpoint_lists_the_tests_that_call_it_and_an_untested_one_is_marked(shop):
    endpoints = {e["id"]: e for e in shop["backend"]["endpoints"]}
    assert endpoints["GET /api/items"]["tests"] == [TESTS + "test_items.py::test_list"]
    assert endpoints["GET /api/items/{item_id}"]["tests"] == [TESTS + "test_items.py::test_one"]
    assert endpoints["PUT /api/items/{item_id}/tags"]["tests"] == [TESTS + "test_items.py::TestTags::test_tag"]
    assert endpoints["DELETE /api/orders/{order_id}"]["tests"] == ["app/frontend/e2e/items.spec.ts"]
    assert endpoints["GET /health"]["tests"] == []
    untested = {tuple(f["parts"]) for f in shop["findings"] if f["kind"] == "untested"}
    assert (SHOP + "main.py", "GET /health") in untested
    assert (SHOP + "routes/items.py", "PATCH /api/items/{item_id}/tags") in untested
    assert (SHOP + "legacy/helpers.py",) in untested  # conftest.py is no test
    assert (SHOP + "domain/item.py",) not in untested  # reached through its importers


def test_the_screens_and_components_get_their_tests(shop):
    modules = by_id(shop["frontend"]["modules"])
    assert modules[SRC + "pages/ItemsPage.tsx"]["tests"] == [SRC + "__tests__/ItemsPage.test.tsx"]
    assert modules[SRC + "pages/ItemPage.tsx"]["tests"] == ["app/frontend/e2e/items.spec.ts"]  # it visits its route
    assert modules[SRC + "components/ItemList.tsx"]["reached"] == [SRC + "__tests__/ItemsPage.test.tsx"]
    routes = {r["path"]: r for r in shop["frontend"]["routes"]}
    assert routes["/items/:id"]["tests"] == ["app/frontend/e2e/items.spec.ts"] and routes["/admin"]["tests"] == []
    untested = {tuple(f["parts"]) for f in shop["findings"] if f["kind"] == "untested"}
    assert (SRC + "pages/Admin.tsx",) in untested and (SRC + "components/ItemList.tsx",) not in untested


def test_a_complex_part_with_few_tests_is_the_riskiest_to_touch(shop):
    risky = [f for f in shop["findings"] if f["kind"] == "risky"]
    assert risky == [
        {
            "kind": "risky",
            "parts": [SHOP + "services/pricing.py"],
            "what": "1 function over the complexity limit and 1 test: the riskiest to touch",
        }
    ]


def test_with_coverage_per_test_the_tests_come_from_the_lines_they_ran(tmp_path):
    root = seed(tmp_path)
    results = root / "crissp/testsuite/results"
    results.mkdir(parents=True)
    contexts = {
        "8": ["tests/test_items.py::test_list|run"],
        "14": ["tests/test_items.py::test_one|run", ""],
        "1": ["tests/test_items.py::test_list|setup"],
    }
    (results / "coverage-backend.json").write_text(
        json.dumps(
            {"files": {"shop/routes/items.py": {"contexts": contexts}, "elsewhere.py": {"contexts": {"1": ["x"]}}}}
        )
    )
    (results / "coverage-plain.json").write_text(json.dumps({"files": {"shop/main.py": {"executed_lines": [1]}}}))
    (results / "coverage-broken.json").write_text("{")
    complex_one = {"file": SRC + "pages/ItemPage.tsx", "function": "ItemPage", "line": 3, "ccn": 20}
    (results / "quality.json").write_text(json.dumps({"complex": [complex_one]}))
    found = architecture.build(root, CONF)
    assert found["tests"]["source"] == "coverage"
    items = by_id(found["backend"]["modules"])[SHOP + "routes/items.py"]
    assert items["tests"] == ["tests/test_items.py::test_list", "tests/test_items.py::test_one"]
    assert [f["tests"] for f in items["functions"]] == [
        ["tests/test_items.py::test_list"],
        ["tests/test_items.py::test_one"],
        [],
    ]
    endpoints = {e["id"]: e for e in found["backend"]["endpoints"]}
    assert endpoints["GET /api/items"]["tests"] == ["tests/test_items.py::test_list"]
    assert endpoints["PUT /api/items/{item_id}/tags"]["tests"] == []
    assert by_id(found["backend"]["modules"])[SHOP + "main.py"]["tests"] == []  # coverage says who ran it
    risky = {tuple(f["parts"]) for f in found["findings"] if f["kind"] == "risky"}
    assert (SRC + "pages/ItemPage.tsx",) in risky  # the quality step's complexity of the frontend


def test_the_command_line_sums_up_the_tests(tmp_path, capsys, monkeypatch):
    seed(tmp_path)
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(
        json.dumps({"steps": [], "architecture": {"tests": ["checks"]}})
    )
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert architecture.main(["architecture.py"]) == 0
    assert "tests: 6 files, from their imports" in capsys.readouterr().out
