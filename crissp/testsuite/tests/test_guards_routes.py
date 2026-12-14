"""The agents' guard holds every route of crissp approve, now and the next one (E12-F2-10, F-232): lib/guards.py's
APPROVE matches an approval module by the shape of its name, so a new row in approve_routes.ROUTES is refused too."""

import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approve_routes
import guards
import quality

GUARDS_CODE_LINES = 435  # guards.py's code lines on 2311e65, by quality's own counter (quality-baseline.json too)


def route_commands(module: str) -> list[str]:
    """The ways an agent runs an approval module itself: as a script, with python -c, and through an import."""
    return [
        f"python3 crissp/testsuite/lib/{module}.py E2-F1-03 AC-1",
        f'python3 -c \'import {module}; {module}.main(["E2-F1-01"], ".")\'',
        f"python3 - <<'EOF'\nfrom {module} import main\nmain([], '.')\nEOF",
        f"cd crissp/testsuite/lib && python3 -c 'import {module}'",
    ]


def bash_verdict(command: str, root: Path) -> tuple[str, str] | None:
    """The guard's verdict on an agent's shell command, as its pre-tool hook gets it."""
    return guards.verdict({"tool_name": "bash", "tool_input": {"command": command}}, root)


def refused_as_approves(command: str, root: Path) -> bool:
    found = bash_verdict(command, root)
    return ("approves", "") in guards.tricks(command, root) and found is not None and found[0] == "deny"


@pytest.mark.parametrize("module", ["approve_amendment", "approve_routes", "approve_tests"])
@pytest.mark.parametrize("form", range(4))
def test_each_route_modules_command_is_refused_as_approves(tmp_path, module, form):
    """covers: E12-F2-10/AC-1: approve_amendment, approve_routes and approve_tests, run as a script, with python -c or
    through an import, are refused as approves (red first on 2311e65 for approve_amendment and approve_routes)"""
    command = route_commands(module)[form]
    assert ("approves", "") in guards.tricks(command, tmp_path), command
    decision, why = bash_verdict(command, tmp_path)
    assert decision == "deny" and "the gatekeeper by hand" in why


def test_the_reviewers_case_through_approve_routes_dispatch_is_refused(tmp_path):
    """covers: E12-F2-10/AC-1: the reviewer's command, the test approval reached through approve_routes.dispatch"""
    command = 'python3 -c \'import approve_routes; approve_routes.dispatch(["test","E2-F1-01"], ".")\''
    assert guards.tricks(command, tmp_path) == [("approves", "")]


def test_every_route_in_routes_and_approve_routes_itself_is_refused(tmp_path):
    """covers: E12-F2-10/AC-2: every module approve_routes.ROUTES names, and approve_routes, read from ROUTES"""
    modules = [m.__name__ for m in approve_routes.ROUTES.values()] + [approve_routes.__name__]
    missed = [(m, c) for m in modules for c in route_commands(m) if not refused_as_approves(c, tmp_path)]
    assert missed == []


def test_a_new_route_in_routes_is_refused_without_a_change_to_the_guard(tmp_path, monkeypatch):
    """covers: E12-F2-10/AC-2: a stand-in route (approve_design) added to ROUTES is refused, guards.py unchanged"""
    monkeypatch.setitem(approve_routes.ROUTES, "design", types.ModuleType("approve_design"))
    new = [m.__name__ for m in approve_routes.ROUTES.values() if m.__name__ == "approve_design"]
    assert new == ["approve_design"]
    missed = [c for c in route_commands(new[0]) if not refused_as_approves(c, tmp_path)]
    assert missed == []


def test_a_route_module_in_a_command_crissp_cannot_read_is_refused(tmp_path):
    """covers: E12-F2-10/AC-2: a command judged whole (an unclosed quote) that names a route module is refused"""
    for module in [m.__name__ for m in approve_routes.ROUTES.values()] + [approve_routes.__name__]:
        assert ("approves", "") in guards.tricks(f"python3 -c 'import {module}", tmp_path), module


@pytest.mark.parametrize(
    "command",
    [
        "python3 crissp/testsuite/lib/gatekeep.py app/x/pyproject.toml --why x",
        "python3 -c 'import gatekeep; gatekeep.approve(...)'",
        "python3 crissp/testsuite/lib/asked.py",
        "python3 -c 'import approval_route; approval_route.said(...)'",
        "python3 - <<'EOF'\nimport approval_route\nEOF",
    ],
)
def test_what_was_refused_before_is_still_refused_as_approves(tmp_path, command):
    """covers: E12-F2-10/AC-3: gatekeep, asked.py and approval_route stay refused (a pin, green on 2311e65)"""
    assert refused_as_approves(command, tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        "crissp approve test E2-F1-01 --why ok",
        "crissp approve amendment E2-F1-01 --why ok",
        "uvx crissp==0.2.5 approve app/x/pyproject.toml --why ok",
        # prose a too-broad pattern (approv\w*, approve\w*) would refuse: approve, approves, approved, approval, approving
        "python3 -c \"print('the product owner approves it: approved, approve, approval, approving')\"",
        "python3 scripts/notes.py --say 'the owner approved the routes; she approves each approval'",
        "node -e \"console.log('approved and approves')\"",
    ],
)
def test_crissp_approve_and_prose_about_approving_still_pass(tmp_path, command):
    """covers: E12-F2-10/AC-3: crissp approve through the crissp command, and prose that mentions approving, pass
    (pins, green on 2311e65; they keep the pattern to the shape of a module's name)"""
    assert ("approves", "") not in guards.tricks(command, tmp_path)


def test_guards_py_does_not_grow():
    """covers: E12-F2-10/AC-4: guards.py's code lines, by quality's own counter, at most what they were on 2311e65"""
    lib = Path(guards.__file__).parent
    lines = len(quality._lines(lib, "guards.py"))
    baseline = json.loads((lib.parent / "quality-baseline.json").read_text())["long_files"]
    assert lines <= GUARDS_CODE_LINES, f"guards.py has {lines} code lines; it was {GUARDS_CODE_LINES}"
    assert lines <= baseline["crissp/testsuite/lib/guards.py"]
