"""E11-F6-01: the crissp tool `complexity` proposes the rewrite of the functions over crissp's limits as one epic
"Readable code", a feature per area and a PBI per function, ordered by what users feel; it writes them only with
write: true, and a re-run adds only what the backlog does not name yet. Lizard is stood in (lizard_kit)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
LIB = TESTS.parent / "lib"
sys.path.insert(0, str(LIB))
sys.path.insert(0, str(TESTS))
import lizard_kit
import rewrite

FILES = LIB.parents[1] / "tool" / "backlog_files.py"
spec = importlib.util.spec_from_file_location("backlog_files_for_rewrite", FILES)
backlog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backlog)

SERVICE = "app/backend/orders/service.py"
ROUTES = "app/backend/orders/routes.py"
EXPORT = "app/backend/reports/export.py"
CART = "app/frontend/src/pages/Cart.tsx"
QUALITY = {
    "complex": [
        {"file": SERVICE, "function": "price", "line": 10, "ccn": 63},
        {"file": SERVICE, "function": "discount", "line": 90, "ccn": 18},
        {"file": EXPORT, "function": "csv", "line": 4, "ccn": 52},
        {"file": CART, "function": "Cart", "line": 7, "ccn": 55},
        {"file": "app/backend/orders/repo.py", "function": "save", "line": 3, "ccn": 31},
    ],
    "cognitive": [
        {"file": SERVICE, "function": "price", "line": 10, "cognitive": 80},
        {"file": EXPORT, "function": "csv", "line": 4, "cognitive": 40},
    ],
}


def module(rel, layer, *, imports=(), tests=(), reached=(), functions=()):
    return {
        "id": rel,
        "layer": layer,
        "imports": list(imports),
        "tests": list(tests),
        "reached": list(reached),
        "functions": list(functions),
    }


MAP = {
    "backend": {
        "modules": [
            module(ROUTES, "route", imports=[SERVICE], tests=["tests/test_routes.py"]),
            module(
                SERVICE,
                "service",
                imports=["app/backend/orders/repo.py"],
                tests=["tests/test_orders.py"],
                reached=["tests/test_routes.py"],
                functions=[{"name": "price", "line": 10, "tests": ["tests/test_orders.py::test_price"]}],
            ),
            module("app/backend/orders/repo.py", "repository"),
            module(EXPORT, "other", tests=["tests/test_export.py"]),
        ],
        "endpoints": [{"id": "POST /orders", "module": ROUTES, "callers": ["app/frontend/src/api.ts"]}],
    },
    "frontend": {
        "modules": [
            module(CART, "screen", imports=["app/frontend/src/api.ts"]),
            module("app/frontend/src/api.ts", "api"),
        ],
        "routes": [{"path": "/cart", "screen": CART}],
    },
    "flows": [{"route": "/cart", "screen": CART, "modules": [CART, "app/frontend/src/api.ts"], "endpoints": []}],
}


def project(tmp_path: Path, quality=QUALITY, found=MAP) -> Path:
    """A seeded project: its backlog, and what the quality step and the architecture map wrote."""
    root = tmp_path / "shop"
    (root / "crissp/backlog").mkdir(parents=True)
    (root / "crissp/backlog/E1-shop.md").write_text("# E1 · Shop\n\n## E1-F1 · Cart     [todo]\n")
    results = root / "crissp/testsuite/results"
    results.mkdir(parents=True)
    (root / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": []}))
    if quality is not None:
        (results / "quality.json").write_text(json.dumps(quality))
    if found is not None:
        (results / "architecture.json").write_text(json.dumps(found))
    return root


def written(root: Path) -> list[str]:
    return [f"{i['id']} {i['title']}" for i in backlog.items(root)]


def test_it_proposes_an_epic_a_feature_per_area_and_a_pbi_per_knot_most_felt_first(tmp_path):
    root = project(tmp_path)
    proposal = rewrite.propose(rewrite.knots(QUALITY), MAP, [])
    assert proposal["threshold"] == 50
    assert [f["title"] for f in proposal["features"]] == [
        "app/backend/orders",  # serves POST /orders and the /cart screen that calls nothing: two
        "Screen /cart",  # one screen
        "app/backend/reports",  # nothing users reach, debt only
    ]
    orders = proposal["features"][0]
    assert orders["serves"] == ["POST /orders"] and orders["debt"] == 80
    [price] = orders["pbis"]
    assert price["key"] == f"{SERVICE}::price" and price["size"] == "L"
    assert price["title"] == "service.py::price from 80 to under 10"
    assert "complexity 63, cognitive complexity 80" in price["done_when"]
    assert "service layer" in price["what"] and "a function of its own" in price["what"]  # the target shape
    assert ROUTES in price["what"]  # its caller stays green
    assert "tests/test_orders.py::test_price" in price["tests"] and "Characterization tests" in price["tests"]
    assert "red-green on the split" in price["done_when"] and "its own commit" in price["done_when"]
    assert "POST /orders" in price["why"]
    cart = proposal["features"][1]["pbis"][0]
    assert cart["size"] == "L" and "a component per part" in cart["what"] and "/cart" in cart["why"]
    export = proposal["features"][2]["pbis"][0]
    assert "no caller on the map" in export["what"] and "tests/test_export.py" in export["tests"]

    said = rewrite.tool(root, {}, backlog)
    assert "3 functions at 50 or more" in said and "Nothing written" in said
    assert said.index("app/backend/orders") < said.index("Screen /cart") < said.index("app/backend/reports")
    assert written(root) == []  # nothing without write: true


def test_with_write_it_writes_through_the_backlog_and_a_re_run_adds_only_what_is_new(tmp_path):
    root = project(tmp_path)
    said = rewrite.tool(root, {"write": True}, backlog)
    assert "Written:" in said and "E2 written" in said
    assert written(root) == [
        "E2-F1-01 service.py::price from 80 to under 10",
        "E2-F2-01 Cart.tsx::Cart from 55 to under 10",
        "E2-F3-01 export.py::csv from 52 to under 10",
    ]
    text = (root / "crissp/backlog/E2-readable-code.md").read_text()
    assert text.startswith("# E2 · Readable code") and "## E2-F1 · app/backend/orders" in text

    again = rewrite.tool(root, {"write": True}, backlog)
    assert "3 already in the backlog" in again and "Nothing new to propose" in again and len(written(root)) == 3

    grown = json.loads(json.dumps(QUALITY))
    grown["complex"].append({"file": ROUTES, "function": "create", "line": 3, "ccn": 51})
    (root / "crissp/testsuite/results/quality.json").write_text(json.dumps(grown))
    said = rewrite.tool(root, {"write": True}, backlog)
    assert "E2-F1-02 routes.py::create from 51 to under 10" in written(root)  # the epic and its feature reused
    assert "E3" not in said and len(written(root)) == 4


def test_a_function_an_item_already_names_is_left_out_even_wrapped(tmp_path):
    root = project(tmp_path)
    epic = root / "crissp/backlog/E1-shop.md"
    epic.write_text(
        epic.read_text() + f"\n### E1-F1-01 · Price     [todo] [M]\nWhat       split {SERVICE}::price, and\n"
        "           app/back-\n           end/x.py::f (wrapped where a hyphen is)\n"
    )
    items = backlog.items(root)

    def keys(report):
        proposal = rewrite.propose(rewrite.knots(report), MAP, items)
        return [p["key"] for f in proposal["features"] for p in f["pbis"]], proposal["planned"]

    assert keys(QUALITY) == ([f"{CART}::Cart", f"{EXPORT}::csv"], 1)
    near = {"complex": [{"file": SERVICE, "function": "price_two", "line": 1, "ccn": 70}]}
    assert keys(near) == ([f"{SERVICE}::price_two"], 0)  # another function whose name starts the same is no match
    assert keys({"complex": [{"file": "app/back-end/x.py", "function": "f", "line": 1, "ccn": 60}]}) == ([], 1)


def test_without_a_function_that_high_the_threshold_comes_down(tmp_path):
    def at(*scores):
        report = {"complex": [{"file": "a.py", "function": f"f{n}", "line": 1, "ccn": s} for n, s in enumerate(scores)]}
        return rewrite.propose(rewrite.knots(report), {}, [])

    assert at(35, 20)["threshold"] == 30 and len(at(35, 20)["features"][0]["pbis"]) == 1
    assert at(20, 15)["threshold"] == 16 and at(20)["features"][0]["pbis"][0]["size"] == "S"
    assert at(30)["features"][0]["pbis"][0]["size"] == "M"
    nothing = at(15)
    assert nothing["threshold"] is None and nothing["features"] == []
    root = project(tmp_path, quality={"complex": [], "cognitive": []})
    assert "No function is over crissp's limits" in rewrite.tool(root, {"write": True}, backlog)
    assert not (root / "crissp/backlog/E2-readable-code.md").exists()


def test_it_measures_and_maps_when_the_checks_have_not_written_their_results(tmp_path):
    root = project(tmp_path, quality=None, found=None)
    (root / "crissp/testsuite/suites.json").write_text(
        json.dumps({"steps": [], "audit": {"quality": {"paths": ["app"]}}})
    )
    code = root / "app/backend/shop"
    code.mkdir(parents=True)
    branches = "".join(f"    if x == {n}:\n        return {n}\n" for n in range(16))
    (code / "knot.py").write_text(f"def knot(x):\n{branches}    return x\n")
    said = rewrite.tool(root, {}, backlog, run=lizard_kit.runner)  # never a real lizard
    assert "knot.py::knot from 17 to under 10" in said and "app/backend/shop" in said
    assert not (root / "crissp/testsuite/results/quality.json").exists()  # measured, nothing written


def test_write_is_true_or_false():
    with pytest.raises(ValueError, match="write is true or false"):
        rewrite.tool(Path("/nowhere"), {"write": "yes"}, backlog)


def test_the_held_knots_come_from_the_baseline():
    knots = rewrite.held(
        {"complex": {"a.py::f": 20, "b.py::g": 16}, "cognitive": {"a.py::f": 31}, "duplicated_lines": 0}
    )
    assert [(k.key, k.ccn, k.cognitive, k.score) for k in knots] == [("a.py::f", 20, 31, 31), ("b.py::g", 16, 0, 16)]


def test_the_tool_names_the_next_deadline_and_one_that_has_passed(tmp_path):  # E11-F6-02
    root = project(tmp_path)
    steps = [{"ceiling": 60, "by": "2020-01-01"}, {"ceiling": 50, "by": "2099-01-01"}]
    (root / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": [], "complexity": {"steps": steps}}))
    said = rewrite.tool(root, {}, backlog)
    assert "Past due: nothing above 60 by 2020-01-01 (suites.json complexity.steps): 1 function still above it" in said
    assert "Next deadline: nothing above 50 by 2099-01-01: 3 functions above it now" in said
    assert rewrite.deadlines([], "2026-12-11", []) == []


def pbi_format():
    """The one PBI format (crissp/tool/pbi_format.py, E11-F12-02), loaded by its path beside the backlog's files."""
    found = importlib.util.spec_from_file_location("pbi_format_for_rewrite", FILES.parent / "pbi_format.py")
    module = importlib.util.module_from_spec(found)
    found.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("file", "coder"),
    [
        (SERVICE, "backend"),
        (CART, "frontend"),
        ("app/frontend/src/cart.js", "frontend"),
        ("app/frontend/src/cart.css", "frontend"),
        *((f"app/frontend/src/cart{suffix}", "frontend") for suffix in (".jsx", ".mjs", ".cjs", ".vue", ".svelte")),
        *((f"app/backend/orders{suffix}", "backend") for suffix in (".go", ".java", ".kt", ".cs")),
        ("app/tools/orders.unknown", "both"),
    ],
)
def test_a_proposed_pbi_has_numbered_criteria_and_its_coder_by_the_file(file, coder):
    """covers: E11-F12-02/AC-7"""
    knot = rewrite.Knot(file, "price", 10, 63, 80)
    proposed = rewrite.pbi(knot, rewrite.Map(MAP).place(knot))
    assert proposed.get("coder") == coder
    fmt = pbi_format()
    assert coder in fmt.CODERS
    assert proposed["done_when"].startswith("AC-1: ") and fmt.unnumbered(proposed["done_when"]) is None
    assert "red-green on the split" in proposed["done_when"]  # the criteria say what they said, numbered


def test_written_pbis_carry_their_numbered_criteria_and_coder(tmp_path):
    """covers: E11-F12-02/AC-7"""
    root = project(tmp_path)
    rewrite.tool(root, {"write": True}, backlog)
    blocks = {i["title"]: i["block"].splitlines() for i in backlog.items(root)}
    assert "Coder      backend" in blocks["service.py::price from 80 to under 10"]
    assert "Coder      frontend" in blocks["Cart.tsx::Cart from 55 to under 10"]
    fmt = pbi_format()
    for lines in blocks.values():
        assert "Stage      todo" in lines and fmt.criteria(fmt.value(lines, "Done when"))


def test_a_written_proposal_gets_the_writer_s_refusals(tmp_path, monkeypatch):
    """covers: E11-F12-02/AC-7"""
    root = project(tmp_path)
    loose = rewrite.pbi
    monkeypatch.setattr(rewrite, "pbi", lambda knot, place: loose(knot, place) | {"done_when": "it works well"})
    with pytest.raises(ValueError, match="AC-1: … AC-2: …"):
        rewrite.tool(root, {"write": True}, backlog)
    monkeypatch.setattr(rewrite, "pbi", lambda knot, place: loose(knot, place) | {"coder": "tester"})
    with pytest.raises(ValueError, match=r"backend.*frontend.*both|both.*frontend.*backend"):
        rewrite.tool(root, {"write": True}, backlog)
    assert written(root) == []  # no PBI written
