"""crissp approve's routes have a module of their own (lib/approve_routes.py, E11-F12-06): ROUTES names each route's
module (test → approve_tests, amendment → approve_amendment), and dispatch(argv, root) sends `crissp approve <route>
...` to that module's main with the rest of argv and the root, or says None when argv names no route. A new route is
one row in ROUTES, never a line in gatekeep.py."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approve_amendment
import approve_routes
import approve_tests
import gatekeep


class Route:
    """A stand-in route module: it records what its main was given and answers with its exit code."""

    def __init__(self, code: int):
        self.code = code
        self.seen: list[tuple[list[str], Path | None]] = []

    def main(self, argv: list[str], root: Path | None = None) -> int:
        self.seen.append((argv, root))
        return self.code


def test_the_routes_are_the_tests_and_the_amendments():
    """covers: E11-F12-06/AC-1: the two routes of today, each to its own module"""
    assert {"test": approve_tests, "amendment": approve_amendment} == approve_routes.ROUTES


def test_dispatch_sends_test_to_its_module_with_the_rest_and_the_root(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-1"""
    root, route = tmp_path.resolve(), Route(3)
    monkeypatch.setitem(approve_routes.ROUTES, "test", route)
    assert approve_routes.dispatch(["test", "E2-F1-01", "AC-1"], root) == 3
    assert route.seen == [(["E2-F1-01", "AC-1"], root)]


def test_dispatch_sends_amendment_to_its_module_with_the_rest_and_the_root(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-1"""
    root, route = tmp_path.resolve(), Route(0)
    monkeypatch.setitem(approve_routes.ROUTES, "amendment", route)
    assert approve_routes.dispatch(["amendment"], root) == 0
    assert approve_routes.dispatch(["amendment", "E2-F1-01", "--by", "Pat"], root) == 0
    assert route.seen == [([], root), (["E2-F1-01", "--by", "Pat"], root)]


def test_dispatch_returns_the_routes_own_exit_code(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-1: a refusal (1) and a usage error (2) come back as they are, never as None or 0"""
    for code in (1, 2):
        monkeypatch.setitem(approve_routes.ROUTES, "test", Route(code))
        assert approve_routes.dispatch(["test"], tmp_path) == code


def test_dispatch_says_none_when_argv_names_no_route(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-4: a gate's files, an option first, or nothing at all are no route"""
    route = Route(0)
    for name in list(approve_routes.ROUTES):
        monkeypatch.setitem(approve_routes.ROUTES, name, route)
    for argv in ([], ["pyproject.toml", "--why", "ruff 0.17"], ["--why", "x", "test"], ["tests"], ["Test"]):
        assert approve_routes.dispatch(argv, tmp_path) is None
    assert route.seen == []


def test_a_new_route_is_one_row_and_crissp_approve_reaches_it(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-2: a stand-in route in ROUTES is reached through gatekeep.main, gatekeep.py unchanged"""
    root, design = tmp_path.resolve(), Route(5)
    monkeypatch.setitem(approve_routes.ROUTES, "design", design)
    assert approve_routes.dispatch(["design", "E2-F1-01"], root) == 5
    assert gatekeep.main(["design", "E2-F1-01"], tmp_path) == 5
    assert design.seen == [(["E2-F1-01"], root), (["E2-F1-01"], root)]
