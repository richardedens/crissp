"""E11-F7-01: the backend map from the code (lib/architecture.py, lib/arch_backend.py, lib/arch_endpoints.py,
lib/arch_graph.py): the Python modules, their imports and layers, the HTTP endpoints (FastAPI, Flask, Django), and a
planted import cycle and layer breach named as findings. On small seeded backends in tmp_path."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))


def load(name):
    spec = importlib.util.spec_from_file_location(f"{name}_under_test", LIB / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


architecture = load("architecture")
arch_backend = load("arch_backend")
arch_endpoints = load("arch_endpoints")
arch_graph = load("arch_graph")

SHOP = {
    "shop/__init__.py": "",
    "shop/main.py": """
from fastapi import FastAPI
from shop.routes import items
from shop.routes.orders import router as orders_router

app = FastAPI()
app.include_router(items.router, prefix="/api")
app.include_router(orders_router, prefix="/api")


@app.get("/health")
def health():
    return {"ok": True}
""",
    "shop/routes/__init__.py": "",
    "shop/routes/items.py": """
from fastapi import APIRouter
from shop.services import item_service

router = APIRouter(prefix="/items")


@router.get("")
def list_items():
    return item_service.all_items()


@router.get("/{item_id}")
async def get_item(item_id: int):
    return item_service.one(item_id)


@router.api_route("/{item_id}/tags", methods=["PUT", "PATCH"])
def tag_item(item_id: int):
    return None
""",
    "shop/routes/orders.py": """
from fastapi import APIRouter
from ..repositories import order_repo

router = APIRouter(prefix="/orders")


@router.delete("/{order_id}")
def cancel(order_id: int):
    order_repo.delete(order_id)
""",
    "shop/services/__init__.py": "",
    "shop/services/item_service.py": """
from shop.repositories.item_repo import fetch_all
from shop.domain.item import Item


def all_items():
    return [Item(x) for x in fetch_all()]


class Catalog:
    def one(self, item_id):
        return item_id
""",
    "shop/repositories/__init__.py": "",
    "shop/repositories/item_repo.py": "from shop.domain.item import Item\n\n\ndef fetch_all():\n    return []\n",
    "shop/repositories/order_repo.py": "import sqlite3\n\n\ndef delete(order_id):\n    sqlite3.connect(':memory:')\n",
    "shop/domain/__init__.py": "",
    "shop/domain/item.py": "from fastapi import HTTPException\nfrom shop.domain.price import Price\n\n\nclass Item:\n    pass\n",
    "shop/domain/price.py": "from shop.domain import item\n\n\nclass Price:\n    pass\n",
    "shop/legacy/helpers.py": "import os\n",
    "shop/broken.py": "def oops(:\n",
    "tests/test_items.py": "from shop.routes import items\n",
    "shop/node_modules/x.py": "import nothing\n",
}


def seed(root: Path, files: dict, base="app/backend") -> Path:
    for rel, text in files.items():
        path = root / base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text.lstrip("\n"))
    return root


def arch(**override):
    conf = {"backend": ["app/backend"], "frontend": [], "tests": [], "layers": [], "exclude": []}
    return {**conf, **override}


@pytest.fixture
def shop(tmp_path):
    return arch_backend.backend(
        seed(tmp_path, SHOP), arch(layers=[{"match": "app/backend/shop/legacy/", "layer": "service"}])
    )


def by_id(items):
    return {m["id"]: m for m in items}


def test_the_modules_with_their_names_layers_and_imports(shop):
    modules = by_id(shop["modules"])
    base = "app/backend/shop/"
    assert set(modules) == {
        base + p
        for p in (
            "__init__.py",
            "main.py",
            "routes/__init__.py",
            "routes/items.py",
            "routes/orders.py",
            "services/__init__.py",
            "services/item_service.py",
            "repositories/__init__.py",
            "repositories/item_repo.py",
            "repositories/order_repo.py",
            "domain/__init__.py",
            "domain/item.py",
            "domain/price.py",
            "legacy/helpers.py",
            "broken.py",
        )
    }  # the tests and node_modules are no parts
    items = modules[base + "routes/items.py"]
    assert items["name"] == "shop.routes.items" and items["layer"] == "route" and items["language"] == "python"
    assert items["imports"] == [base + "services/item_service.py"] and items["external"] == ["fastapi"]
    assert [f["name"] for f in items["functions"]] == ["list_items", "get_item", "tag_item"]
    assert items["functions"][0]["line"] == 8 and items["functions"][0]["end"] == 9
    assert modules[base + "routes/orders.py"]["imports"] == [base + "repositories/order_repo.py"]  # relative import
    assert modules[base + "main.py"]["imports"] == [base + "routes/items.py", base + "routes/orders.py"]
    assert modules[base + "main.py"]["layer"] == "route"  # it declares an endpoint
    service = modules[base + "services/item_service.py"]
    assert service["layer"] == "service" and [f["name"] for f in service["functions"]] == ["all_items", "Catalog.one"]
    assert modules[base + "repositories/item_repo.py"]["layer"] == "repository"
    assert modules[base + "domain/item.py"]["layer"] == "domain"
    assert modules[base + "domain/price.py"]["imports"] == [base + "domain/item.py"]
    assert modules[base + "legacy/helpers.py"]["layer"] == "service"  # suites.json says so
    assert modules[base + "__init__.py"]["name"] == "shop" and modules[base + "__init__.py"]["layer"] == "other"
    assert shop["problems"] == ["app/backend/shop/broken.py: line 1: invalid syntax"]


def test_the_endpoints_with_method_path_and_handler(shop):
    endpoints = {e["id"]: e for e in shop["endpoints"]}
    assert set(endpoints) == {
        "GET /health",
        "GET /api/items",
        "GET /api/items/{item_id}",
        "PUT /api/items/{item_id}/tags",
        "PATCH /api/items/{item_id}/tags",
        "DELETE /api/orders/{order_id}",
    }
    one = endpoints["GET /api/items/{item_id}"]
    assert one == {
        "id": "GET /api/items/{item_id}",
        "method": "GET",
        "path": "/api/items/{item_id}",
        "handler": "get_item",
        "module": "app/backend/shop/routes/items.py",
        "line": 13,
        "end": 14,
        "framework": "fastapi",
    }


def test_a_planted_cycle_and_layer_breaches_are_findings(shop):
    found = shop["findings"]
    assert {"kind": "cycle", "parts": ["app/backend/shop/domain/item.py", "app/backend/shop/domain/price.py"]} in [
        {"kind": f["kind"], "parts": f["parts"]} for f in found
    ]
    breaches = [(f["parts"], f["what"]) for f in found if f["kind"] == "layer"]
    assert (
        ["app/backend/shop/routes/orders.py", "app/backend/shop/repositories/order_repo.py"],
        "a route imports a repository directly: go through a service",
    ) in breaches
    assert (["app/backend/shop/domain/item.py", "fastapi"], "the domain imports the web framework fastapi") in breaches
    assert len(breaches) == 2  # a service reaching a repository and the domain is no breach


FLASK = {
    "site/__init__.py": "",
    "site/app.py": """
from flask import Flask
from site.views import shop

app = Flask(__name__)
app.register_blueprint(shop.bp, url_prefix="/shop")


@app.route("/")
def index():
    return "hi"
""",
    "site/views/shop.py": """
from flask import Blueprint

bp = Blueprint("shop", __name__, url_prefix="/v1")


@bp.route("/cart/<int:cart_id>", methods=["GET", "POST"])
def cart(cart_id):
    return ""


@bp.post("/pay")
def pay():
    return ""


@bp.websocket("/live")
def live():
    return ""


@bp.route(variable)
def nameless():
    return ""


@routers()[0].get("/odd")
def odd():
    return ""


@decorated
@bp.something("/x")
def other():
    return ""
""",
}


def test_flask_routes_blueprints_and_their_prefixes(tmp_path):
    found = arch_backend.backend(seed(tmp_path, FLASK), arch())
    assert sorted(e["id"] for e in found["endpoints"]) == [
        "GET /",
        "GET /odd",
        "GET /shop/v1/cart/<int:cart_id>",
        "POST /shop/v1/cart/<int:cart_id>",
        "POST /shop/v1/pay",
    ]
    assert {e["framework"] for e in found["endpoints"]} == {"flask"}


DJANGO = {
    "proj/urls.py": """
from django.urls import include, path, re_path
from shop import views

urlpatterns = [
    path("", views.home),
    path("api/", include("shop.urls")),
    re_path(r"^legacy/(?P<pk>[0-9]+)/$", views.legacy),
]
""",
    "shop/__init__.py": "",
    "shop/views.py": "from django.http import HttpResponse\n\n\ndef home(request):\n    return HttpResponse()\n",
    "shop/urls.py": """
from django.urls import path
from . import views

urlpatterns = [
    path("items/<int:pk>/", views.ItemView.as_view()),
    path("items/", views.items, name="items"),
    path(name_only),
]
""",
    "other/paths.py": "from pathlib import Path\n\n\ndef path(a, b):\n    return Path(a)\n\n\nx = path('a/', b)\n",
}


def test_django_urls_with_include_prefixes(tmp_path):
    found = arch_backend.backend(seed(tmp_path, DJANGO), arch())
    endpoints = {e["id"]: e for e in found["endpoints"]}
    assert set(endpoints) == {"ANY /", "ANY /api/items/<int:pk>", "ANY /api/items", "ANY /legacy/(?P<pk>[0-9]+)"}
    assert endpoints["ANY /api/items/<int:pk>"]["handler"] == "views.ItemView"
    assert endpoints["ANY /"]["handler"] == "views.home" and endpoints["ANY /"]["framework"] == "django"
    assert by_id(found["modules"])["app/backend/proj/urls.py"]["layer"] == "route"


def test_paths_are_matched_with_their_parameters_whatever_their_style():
    same = arch_graph.same_path
    assert same("/api/items/${id}", "/api/items/{item_id}")
    assert same("/api/items/{}/", "/api/items/<int:pk>")
    assert same("/items/:id?sort=asc", "/items/{id}")
    assert same("/legacy/(?P<pk>[0-9]+)", "/legacy/7")
    assert not same("/items", "/items/{id}") and not same("/items/a", "/items/b")


def test_import_cycles_of_any_length_and_none_without_one():
    edges = {"a": ["b"], "b": ["c"], "c": ["a", "d"], "d": [], "e": ["e"], "f": ["g"], "g": ["f"]}
    assert arch_graph.cycles(edges) == [["a", "b", "c"], ["f", "g"]]
    assert arch_graph.cycles({"a": ["b"], "b": []}) == []


def test_a_module_without_a_place_and_one_outside_any_root(tmp_path):
    seed(tmp_path, {"loose.py": "import shop.missing\nfrom . import sibling\nfrom .. import far\n"})
    found = arch_backend.backend(tmp_path, arch(backend=["app/backend", "not/there"], exclude=["*/skip/*"]))
    loose = by_id(found["modules"])["app/backend/loose.py"]
    assert loose["imports"] == [] and loose["external"] == ["shop"] and loose["layer"] == "other"


def test_two_roots_resolve_their_own_modules_first(tmp_path):
    seed(tmp_path, {"util.py": "", "main.py": "import util\n"}, base="one")
    seed(tmp_path, {"util.py": "", "helper.py": "", "main.py": "import util\nimport helper\n"}, base="two")
    seed(tmp_path, {"skip/gone.py": ""}, base="two")
    found = arch_backend.backend(tmp_path, arch(backend=["one", "two"], exclude=["two/skip/*"]))
    modules = by_id(found["modules"])
    assert modules["one/main.py"]["imports"] == ["one/util.py"]
    assert modules["two/main.py"]["imports"] == ["two/helper.py", "two/util.py"]
    assert "two/skip/gone.py" not in modules


def test_one_unique_module_of_another_root_is_found_by_its_name(tmp_path):
    seed(tmp_path, {"main.py": "import project\nfrom tool import server\n"}, base="lib2")
    seed(tmp_path, {"project.py": ""}, base="lib")
    seed(tmp_path, {"tool/server.py": "", "tool/__init__.py": ""}, base="src")
    found = arch_backend.backend(tmp_path, arch(backend=["lib", "lib2", "src"]))
    assert by_id(found["modules"])["lib2/main.py"]["imports"] == ["lib/project.py", "src/tool/server.py"]


def test_layers_by_file_name_and_folder(tmp_path):
    layer = arch_backend.layer_of
    assert layer("app/backend/shop/order_service.py", []) == "service"
    assert layer("app/backend/shop/db/session.py", []) == "repository"
    assert layer("app/backend/shop/api/v1/orders.py", []) == "route"
    assert layer("app/backend/shop/models.py", []) == "domain"
    assert layer("app/backend/shop/x.py", [{"match": "app/backend/shop/x.py", "layer": "domain"}]) == "domain"


def test_the_map_is_written_and_summed_up(tmp_path, capsys, monkeypatch):
    seed(tmp_path, SHOP)
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": []}))
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert architecture.main(["architecture.py"]) == 0
    written = json.loads((tmp_path / "crissp/testsuite/results/architecture.json").read_text())
    assert written["version"] == 1 and len(written["backend"]["endpoints"]) == 6
    out = capsys.readouterr().out
    assert "backend: 15 modules, 6 endpoints" in out and "cycle" in out and "results/architecture.json" in out


def test_the_command_line_names_the_parts_to_map(tmp_path, capsys, monkeypatch):
    seed(tmp_path, {"main.py": "import os\n"}, base="lib")
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": []}))
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert architecture.main(["architecture.py", "--backend", "lib"]) == 0
    assert "backend: 1 modules, 0 endpoints" in capsys.readouterr().out
    assert architecture.main(["architecture.py", "--backend"]) == 2
    assert "usage" in capsys.readouterr().err.lower()


def test_a_wrong_configuration_is_said(tmp_path, capsys, monkeypatch):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"architecture": []}))
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert architecture.main(["architecture.py"]) == 1
    assert "architecture must be an object" in capsys.readouterr().err
