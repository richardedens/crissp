"""E11-F10-03: covered answers which tests reach a frontend file or function: the tests that import it (the TypeScript
side, frontend-lint/refactor/covered.mjs, here a stand-in), the uxsuite journeys and screen tests that name its route or
screen, and what the frontend's coverage report says of its lines; none is "none: pin it first"."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_covered as rc
import refactor_tools

FILE = "app/frontend/src/pages/OrdersPage.tsx"
DIRECT = {"test": "app/frontend/src/pages/OrdersPage.test.tsx", "via": []}
BARREL = {"test": "app/frontend/tests/orders.spec.tsx", "via": ["app/frontend/src/pages/index.ts"]}


def reached(**over) -> dict:
    """What the TypeScript side answers for FILE: two tests, its route and its screen."""
    base = {"file": FILE, "unit": None, "tests": [DIRECT, BARREL], "routes": [], "screens": ["orders"], "scanned": 9}
    return base | {"routes": [{"route": "/orders/:id", "from": "app/frontend/src/router.tsx"}]} | over


class Side:
    """A stand-in for refactor_node.ask: what covered.mjs was asked, and what it answers."""

    def __init__(self, answer: dict):
        self.answer, self.calls = answer, []

    def __call__(self, root, script, request):
        self.calls.append((root, script, request))
        return self.answer


@pytest.fixture
def project(tmp_path, monkeypatch):
    src = tmp_path / "app" / "frontend" / "src" / "pages"
    src.mkdir(parents=True)
    (src / "OrdersPage.tsx").write_text("export function OrdersPage() {}\n")
    (tmp_path / "app" / "frontend" / "package.json").write_text("{}")
    side = Side(reached())
    monkeypatch.setattr(rc.refactor_node, "ask", side)
    return tmp_path, side


def write(root: Path, rel: str, data) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))
    return path


def report(root: Path, statements: dict, path: str | None = None) -> Path:
    """An Istanbul coverage-final.json for FILE: {line: times run}, one statement per line."""
    entry = {
        "path": path or str(root / FILE),
        "statementMap": {str(i): {"start": {"line": line}, "end": {"line": line}} for i, line in enumerate(statements)},
        "s": {str(i): runs for i, runs in enumerate(statements.values())},
    }
    return write(root, "app/frontend/coverage/coverage-final.json", {entry["path"]: entry})


def test_the_tool_says_when_to_call_it():
    (tool,) = rc.TOOLS
    assert tool["name"] == "covered"
    assert "before changing a function" in tool["description"] and "pin it first" in tool["description"]
    schema = tool["inputSchema"]
    assert schema["required"] == ["file"] and schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"file", "function"}


def test_the_registry_offers_it():
    assert "covered" in refactor_tools.loaded()
    assert [t["name"] for t in refactor_tools.loaded()["covered"].TOOLS] == ["covered"]


@pytest.mark.parametrize(
    ("args", "said"),
    [
        ({"file": "app/backend/orders.py"}, r"Python comes with E11-F10-10"),
        ({"file": "app/frontend/src/look.css"}, r"\.ts, \.tsx, \.js, \.jsx, \.mjs or \.cjs"),
        ({"file": "app/frontend/src/Nothing.tsx"}, r"No file app/frontend/src/Nothing\.tsx"),
        ({"file": "../elsewhere/Page.tsx"}, r"outside the project"),
        ({"file": ""}, r"file: the path of a frontend file"),
        ({}, r"file: the path of a frontend file"),
        ({"file": FILE, "function": 3}, r"function: a name"),
        ({"file": FILE, "line": 3}, r"unknown argument line"),
    ],
)
def test_a_wrong_question_is_said(project, args, said):
    root, side = project
    with pytest.raises(ValueError, match=said):
        rc.answer(root, "covered", args)
    assert side.calls == []


def test_another_tool_is_not_answered(project):
    with pytest.raises(ValueError, match="unknown tool uses"):
        rc.answer(project[0], "uses", {"file": FILE})


def test_the_tests_that_import_it_come_with_the_chain_between(project):
    """covers: E11-F10-03/AC-1, AC-2 (the tests that import it with the path between; its route and screen)"""
    root, side = project
    said = rc.answer(root, "covered", {"file": FILE, "function": "OrdersPage"})
    assert side.calls == [(root, "covered", {"file": FILE, "function": "OrdersPage"})]
    assert "Tests that import it, file by file (2):" in said
    assert "- app/frontend/src/pages/OrdersPage.test.tsx (directly)" in said
    assert "- app/frontend/tests/orders.spec.tsx via app/frontend/src/pages/index.ts" in said
    assert "Routes: /orders/:id (app/frontend/src/router.tsx). Screens: orders." in said
    assert rc.NONE not in said


def test_tests_for_is_the_list_other_tools_use(project):
    """covers: E11-F10-03/AC-1, AC-2 (tests_for: the importing tests with their chain, and a journey)"""
    root, side = project
    write(root, "crissp/uxsuite/walks/orders.json", {"steps": [{"do": "goto", "path": "/orders/12?tab=all"}]})
    found = rc.tests_for(root, FILE, "OrdersPage")
    assert found == [
        {"test": DIRECT["test"], "kind": "import", "via": []},
        {"test": BARREL["test"], "kind": "import", "via": BARREL["via"]},
        {"test": "crissp/uxsuite/walks/orders.json", "kind": "journey", "via": []},
    ]
    assert side.calls[-1][2] == {"file": FILE, "function": "OrdersPage"}
    rc.tests_for(root, FILE)
    assert side.calls[-1][2] == {"file": FILE}


def test_the_journeys_that_go_to_its_route(project):
    """covers: E11-F10-03/AC-2 (the journeys that go to its route, and those that do not)"""
    root, side = project
    side.answer = reached(routes=[{"route": "/orders/:id", "from": "r.tsx"}, {"route": "items", "from": "r.tsx"}])
    write(root, "crissp/uxsuite/walks/order.json", {"steps": [{"do": "shot"}, {"do": "goto", "path": "/orders/7#top"}]})
    write(root, "crissp/uxsuite/walks/nested.json", {"steps": [{"do": "goto", "path": "/shop/items/"}]})
    write(root, "crissp/uxsuite/walks/list.json", {"steps": [{"do": "goto", "path": "/orders"}]})
    write(root, "crissp/uxsuite/walks/home.json", {"steps": [{"do": "goto", "path": "/"}, {"do": "goto"}]})
    write(root, "crissp/uxsuite/walks/broken.json", "{not json")
    write(root, "crissp/uxsuite/walks/odd.json", ["steps"])
    found = {hit["test"]: hit["kind"] for hit in rc.tests_for(root, FILE) if hit["kind"] != "import"}
    assert found == {"crissp/uxsuite/walks/nested.json": "journey", "crissp/uxsuite/walks/order.json": "journey"}
    said = rc.answer(root, "covered", {"file": FILE})
    assert "- crissp/uxsuite/walks/order.json (journey: goes to /orders/7#top)" in said


def test_the_root_route_is_its_own(project):
    """covers: E11-F10-03/AC-2 (the root route matches only the root)"""
    root, side = project
    side.answer = reached(routes=[{"route": "/", "from": "r.tsx"}, {"route": "", "from": "r.tsx"}], screens=[])
    write(root, "crissp/uxsuite/walks/home.json", {"steps": [{"do": "goto", "path": "/"}]})
    write(root, "crissp/uxsuite/walks/deep.json", {"steps": [{"do": "goto", "path": "/a"}]})
    assert [hit["test"] for hit in rc.tests_for(root, FILE)][2:] == ["crissp/uxsuite/walks/home.json"]


def test_the_screen_tests_that_name_its_screen_or_its_route(project):
    """covers: E11-F10-03/AC-2 (the screen tests of its screen or route)"""
    root, side = project
    side.answer = reached(screens=["orders", "order-row"])
    write(root, "tests/ui/E2-F1-03-orders.json", {"criteria": []})
    write(root, "tests/ui/E2-F1-04.json", {"mockup": "order-row"})
    write(root, "tests/ui/E2-F1-05.json", {"criteria": [{"steps": [{"open": "/orders/3"}, "See the order"]}], "at": 3})
    write(root, "tests/ui/E2-F1-06-cart.json", {"mockup": "cart", "criteria": [{"steps": ["/cart"]}]})
    write(root, "tests/ui/E2-F1-07.json", "not json")
    write(root, "tests/ui/notes.txt", "orders")
    said = rc.answer(root, "covered", {"file": FILE})
    assert "Journeys and screen tests (3):" in said
    assert "- tests/ui/E2-F1-03-orders.json (screen test: screen orders)" in said
    assert "- tests/ui/E2-F1-04.json (screen test: screen order-row)" in said
    assert "- tests/ui/E2-F1-05.json (screen test: goes to /orders/3)" in said
    assert "E2-F1-06" not in said and "E2-F1-07" not in said


def test_none_reaching_it_says_pin_it_first(project):
    """covers: E11-F10-03/AC-4"""
    root, side = project
    side.answer = reached(tests=[], routes=[], screens=[])
    said = rc.answer(root, "covered", {"file": FILE})
    assert f"Tests: {rc.NONE}." in said
    assert "Routes: none found in the code. Screens: none." in said
    assert rc.tests_for(root, FILE) == []


def test_many_tests_are_counted_past_the_first_ten(project):
    """covers: E11-F10-03/AC-1 (a long chain is shortened, the rest counted)"""
    root, side = project
    many = [
        {"test": f"app/frontend/src/t{i:02}.test.tsx", "via": [f"a{i}.ts", "b.ts", "c.ts", "d.ts"]} for i in range(14)
    ]
    side.answer = reached(tests=many)
    for i in range(3):
        write(root, f"tests/ui/E1-F1-0{i}-orders.json", {})
    said = rc.answer(root, "covered", {"file": FILE})
    assert "t09.test.tsx via a9.ts > b.ts > … > d.ts" in said
    assert "t10.test.tsx" not in said and "E1-F1-00" not in said
    assert "… and 4 more." in said and "… and 3 more." in said
    assert len(said) < 1500


def test_without_a_coverage_report_it_says_there_is_none(project):
    """covers: E11-F10-03/AC-3 (without a report it says it has none)"""
    root, _ = project
    said = rc.answer(root, "covered", {"file": FILE})
    assert "Coverage: no report (app/frontend/coverage/coverage-final.json)" in said


def test_without_a_package_json_there_is_no_report(project):
    """covers: E11-F10-03/AC-3 (no package, no report: said)"""
    root, _ = project
    (root / "app" / "frontend" / "package.json").unlink()
    assert "Coverage: no package.json above the file" in rc.answer(root, "covered", {"file": FILE})


def test_the_functions_lines_that_ran_and_those_that_did_not(project):
    """covers: E11-F10-03/AC-3 (the function's lines that ran and those that did not)"""
    root, side = project
    side.answer = reached(unit={"name": "OrdersPage", "start": 2, "end": 9})
    report(root, {1: 5, 2: 1, 3: 0, 4: 0, 5: 2, 7: 0, 9: 1, 12: 0})
    said = rc.answer(root, "covered", {"file": FILE, "function": "OrdersPage"})
    assert said.startswith(f"covered {FILE}, OrdersPage (lines 2-9)")
    assert "Coverage (app/frontend/coverage/coverage-final.json): 3 of 6 statements ran; not run: lines 3-4, 7." in said


@pytest.mark.parametrize(
    ("statements", "unit", "said"),
    [
        ({1: 1, 2: 4}, None, "all 2 statements ran."),
        ({1: 0, 2: 0, 3: 1}, {"name": "f", "start": 1, "end": 2}, "none of its 2 statements ran."),
        ({1: 1}, {"name": "f", "start": 4, "end": 6}, "no statements in lines 4-6."),
        ({}, None, "no statements in it."),
        (
            {1: 1} | dict.fromkeys(range(3, 50, 2), 0),
            None,
            "1 of 25 statements ran; not run: lines 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, …",
        ),
    ],
)
def test_what_the_report_says(project, statements, unit, said):
    """covers: E11-F10-03/AC-3"""
    root, side = project
    side.answer = reached(unit=unit)
    report(root, statements)
    assert said in rc.answer(root, "covered", {"file": FILE})


def test_a_report_written_elsewhere_is_matched_by_its_path_in_the_package(project):
    """covers: E11-F10-03/AC-3 (a report written on another machine)"""
    root, _ = project
    report(root, {1: 1}, path="/ci/build/app/frontend/src/pages/OrdersPage.tsx")
    assert "all 1 statements ran." in rc.answer(root, "covered", {"file": FILE})


def test_a_file_the_report_has_not_seen_is_said_and_so_is_an_old_report(project):
    """covers: E11-F10-03/AC-3 (a report without the file, or older than it)"""
    root, _ = project
    old = report(root, {1: 1}, path="/ci/other/Thing.tsx")
    os.utime(old, (1, 1))
    said = rc.answer(root, "covered", {"file": FILE})
    assert "the file is not in it: no test loaded it" in said and "older than the file" in said


@pytest.mark.parametrize("content", ["not json", "[1, 2]", json.dumps({"x": {"path": 3}})])
def test_a_report_that_is_no_istanbul_json_is_said(project, content):
    """covers: E11-F10-03/AC-3 (a broken report is said, never read as coverage)"""
    root, _ = project
    write(root, "app/frontend/coverage/coverage-final.json", content)
    said = rc.answer(root, "covered", {"file": FILE})
    assert "is no Istanbul JSON" in said or "the file is not in it" in said


def test_a_typical_answer_stays_small(project):
    root, side = project
    side.answer = reached(unit={"name": "OrdersPage", "start": 1, "end": 30})
    report(root, {i: i % 3 for i in range(1, 31)})
    for i in range(4):
        write(root, f"tests/ui/E2-F1-0{i}-orders.json", {})
    assert len(rc.answer(root, "covered", {"file": FILE, "function": "OrdersPage"})) < 1500


def test_no_test_reaching_it_is_answered_in_the_criterions_own_words(project):
    """covers: E11-F10-03/AC-4 (the words of the criterion, not the module's constant; what covered.mjs answers for a
    component no test imports and no route renders)"""
    root, side = project
    side.answer = {"file": FILE, "unit": None, "tests": [], "routes": [], "screens": ["lonely"], "scanned": 16}
    said = rc.answer(root, "covered", {"file": FILE})
    assert "none: pin it first" in said.splitlines()[1]


def test_a_journey_alone_is_a_test_that_reaches_it(project):
    """covers: E11-F10-03/AC-2, AC-4 (no test imports it, but a journey goes to its route: that is no "none")"""
    root, side = project
    side.answer = reached(tests=[], screens=[])
    write(root, "crissp/uxsuite/walks/order.json", {"steps": [{"do": "goto", "path": "/orders/7"}]})
    said = rc.answer(root, "covered", {"file": FILE})
    assert "none: pin it first" not in said
    assert "- crissp/uxsuite/walks/order.json (journey: goes to /orders/7)" in said
