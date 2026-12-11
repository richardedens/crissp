"""E11-F7-04: what the Architecture page (dashboard/architecture.html and its arch-*.js) draws, run by node with the UX
suite's stand-in for the browser (crissp/uxsuite/tests/page_kit.py), on maps built without hand work: a seeded small app
(a FastAPI backend and a React frontend, lib/arch_cache.py) and crissp's own repository. The layers left to right, the
zoom from parts to modules to functions, a click's callers, callees, endpoints, tests and complexity with its link to
/complexity, the flow of each screen down to the data, and the findings."""

import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
PAGE = HERE.parent / "dashboard" / "architecture.html"
sys.path.insert(0, str(HERE.parent / "lib"))
sys.path.insert(0, str(HERE.parents[1] / "uxsuite" / "tests"))
import architecture
import architecture_page
import project
from page_kit import run, text
from test_arch_cache import seeded

SRC = "app/frontend/src/"
ROUTES = "app/backend/shop/routes"


def shop_state(tmp_path: Path) -> dict:
    root = seeded(tmp_path)
    results = root / "crissp/testsuite/results"
    results.mkdir(parents=True)
    over = {"file": f"{ROUTES}/items.py", "function": "list_items", "line": 8, "ccn": 18, "over": ["ccn"]}
    quality = {"candidates": [over], "sizes": [{"file": f"{ROUTES}/items.py", "lines": 20, "worst": 18}]}
    (results / "quality.json").write_text(json.dumps(quality))
    return architecture_page.state(root)


def heads(view: str) -> list[str]:
    return re.findall(r"<text class=\"col\" x=\"\d+\" y=\"\d+\">([^<]+)</text>", view)


def test_the_seeded_app_draws_its_layers_left_to_right_and_zooms_from_parts_to_modules_to_functions(tmp_path):
    state = shop_state(tmp_path)
    script = f"""
    keep('parts');
    await click('g[data-node="{ROUTES}"]'); keep('part');
    await click('button[data-zoom="{ROUTES}"]'); keep('zoomed');
    await click('g[data-node="{ROUTES}/items.py"]'); keep('module');
    await click('button[data-level="parts"]'); keep('back');
    """
    parts, part, zoomed, module, back = run(state, script, web=PAGE)
    assert parts["stamp"].startswith("commit ") and parts["stamp"].endswith(" · live")
    assert heads(parts["view"]) == [
        "Screens",
        "Components",
        "API client",
        "Endpoints",
        "Services",
        "Domain",
        "Data",
        "Other",
    ]
    assert f'data-node="{ROUTES}" data-kind="part"' in parts["view"] and "Click a part or a module" in parts["view"]
    assert '<path class="edge forward"' in parts["view"]  # imports and calls between the parts, left to right
    said = text(part["view"])
    assert "Zoom in: its 3 module(s)" in said
    assert f"Callers 3 app/backend/shop {SRC}api {SRC}pages" in said  # main.py imports it, the frontend calls it
    assert "Callees 2 app/backend/shop/services app/backend/shop/repositories" in said
    assert "GET /api/items 2 caller(s)" in said and "Complexity Worst 18 · 1 function(s) over the limits" in said
    assert f'href="/dashboard/complexity.html#part={ROUTES.replace("/", "%2F")}"' in part["view"]
    assert heads(zoomed["view"]) == ["Endpoints"] and f'data-node="{ROUTES}/orders.py"' in zoomed["view"]
    said = text(module["view"])
    assert f"{ROUTES}/items.py" in said and "backend · route" in said
    assert "Callees 1 item_service.py" in said and "Callers 4 main.py client.ts legacy.js ItemPage.tsx" in said
    assert "Tests 1 app/backend/tests/test_items.py" in said
    assert "Functions 3 list_items line 8, cognitive 0 ▲ ccn get_item" in said  # the zoom's last level: its functions
    assert 'class="node L-route sel"' in module["view"]
    assert "Endpoints" in heads(back["view"]) and "Click a part or a module" in back["view"]


def test_a_module_from_a_list_is_shown_among_its_part_and_enter_selects_a_node(tmp_path):
    state = shop_state(tmp_path)
    script = f"""
    await click('button[data-level="modules"]'); keep('all');
    await key('Enter', {{ target: node('g[data-node="{SRC}api/client.ts"]') }}); keep('entered');
    await click('button[data-level="parts"]'); await click('g[data-node="{SRC}api"]');
    await click('button[data-zoom="{SRC}api"]'); await click('g[data-node="{SRC}api/client.ts"]');
    await click('button[data-node="{ROUTES}/items.py"]'); keep('elsewhere');
    await key('x', {{ target: node('g[data-node="{ROUTES}/items.py"]') }}); keep('ignored');
    """
    every, entered, elsewhere, ignored = run(state, script, web=PAGE)
    drawn = len(state["map"]["backend"]["modules"]) + len(state["map"]["frontend"]["modules"])
    assert len(re.findall(r'<g class="node', every["view"])) == drawn and "Part " not in text(every["view"])
    said = text(entered["view"])
    assert "GET /api/items → GET /api/items" in said and "ANY /api/items" in said and 'L-api sel"' in entered["view"]
    assert "Part " not in said  # every module stays drawn: the one selected is among them
    assert f"Part {ROUTES} : its modules" in text(elsewhere["view"])  # a callee in another part: its part comes up
    assert ignored["view"] == elsewhere["view"]


def test_the_flow_of_each_screen_down_to_the_data_and_the_findings(tmp_path):
    (out,) = run(shop_state(tmp_path), "keep('open');", web=PAGE)
    said = text(out["view"])
    flow = said[said.index("Flows per screen") : said.rindex("Findings")]
    assert "/items/:id → ItemPage.tsx" in flow and "Calls GET /api/items/{} POST /api/reviews" in flow
    assert "Endpoints GET /api/items/{item_id}" in flow and "Down to items.py item_service.py" in flow
    assert "item_repo.py" in flow and "item.py" in flow  # services, domain and data behind the endpoint
    findings = said[said.rindex("Findings") :]
    assert "Import cycles" in findings and "Layer breaches" in findings and "Calls no endpoint answers" in findings
    assert "POST /api/reviews matches no endpoint of the backend" in findings and "Untested" in findings


def test_crissps_own_repository_draws_without_hand_work():
    found = architecture.build(REPO, project.load(REPO)["architecture"])
    state = {"product": "C.R.I.S.S.P.", "monogram": "C", "map": found, "complexity": {"worst": {}, "over": {}}}
    script = """keep('parts'); await click('g[data-node="crissp/testsuite/lib"]');
    await click('button[data-zoom="crissp/testsuite/lib"]'); keep('lib');"""
    parts, lib = run(state, script, web=PAGE)
    assert "Other" in heads(parts["view"])  # crissp's folders are named by what they do, not by layer
    assert '<path class="edge same"' in parts["view"]  # imports within one layer: an arc beside it
    assert 'data-node="crissp/testsuite/dashboard" data-kind="part"' in parts["view"]
    assert 'data-node="crissp/testsuite/lib/serve.py"' in lib["view"] and "No screen with a route" in lib["view"]
    assert "Endpoints" in heads(lib["view"])  # the modules that serve HTTP are endpoints


def test_the_layers_go_left_to_right_where_they_fit_and_top_to_bottom_on_a_phone(tmp_path):
    script = """
    innerWidth = 1440; await fire('resize', {}, 'window'); keep('laptop');
    innerWidth = 390; await fire('resize', {}, 'window'); keep('phone');
    """
    laptop, phone = run(shop_state(tmp_path), script, web=PAGE)
    assert "in 8 layers, left to right" in laptop["view"] and "in 8 layers, top to bottom" in phone["view"]
    width = int(re.search(r'<svg class="arch" viewBox="0 0 (\d+) ', phone["view"]).group(1))
    assert width <= 390 - 70  # nothing runs past a phone's screen
    assert heads(phone["view"]) == heads(laptop["view"])  # the same layers, in the same order
    places = [
        tuple(map(int, at)) for at in re.findall(r'<g class="node.*?<rect x="(\d+)" y="(\d+)"', phone["view"], re.S)
    ]
    assert places and places == sorted(
        places, key=lambda at: (at[1], at[0])
    )  # tab order reads as the picture: the top first


def test_without_a_map_or_without_the_server_the_page_says_what_to_do():
    (out,) = run({"product": "Shop", "monogram": "S", "map": None, "complexity": {}}, "keep('x');", web=PAGE)
    assert "suites.json cannot be read" in out["view"] and out["stamp"] == "live"
    (out,) = run({"__down": True}, "keep('x');", web=PAGE)
    assert "crissp dashboard" in text(out["view"]) and "/architecture" in out["view"]
