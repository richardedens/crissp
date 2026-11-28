"""F-178: no vague red. Every failing step says one next action (a test, a file:line, else stop and ask), and after two
failed tries in a row to stop and ask the product owner, never to loosen a gate."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import nextstep
import run


def test_the_next_action_is_the_first_place_the_log_names():
    pytest_log = "....F\nFAILED tests/test_cart.py::test_total_has_vat - assert 10 == 12\n"
    assert nextstep.action("backend", pytest_log) == (
        "make test_total_has_vat in tests/test_cart.py pass: fix the code, never the test, the lint or the gate's "
        "settings (results/backend.log says why)"
    )
    gate_log = "  ✗ app/backend/cart.py:14: changed line not covered\n"
    assert nextstep.action("gate", gate_log) == (
        "cover app/backend/cart.py:14 with a test of what it does (a pragma does not count)"
    )
    ruff_log = "app/backend/cart.py:3:1: F401 [*] `os` imported but unused\nFound 1 error.\n"
    assert nextstep.action("backend-lint", ruff_log).startswith("app/backend/cart.py:3: F401 [*] `os` imported")
    held = "audit: problems\n  - image python:3.13-slim: not pinned by digest: use dhi.io/python@sha256:<digest>\n"
    assert (
        nextstep.action("audit", held)
        == "image python:3.13-slim: not pinned by digest: use dhi.io/python@sha256:<digest>"
    )
    quality = (
        "complex  a.py::b  cyclomatic complexity 17 (line 4)\nREGRESSION crissp/x.py::grow grew more complex: 19\n"
    )
    assert nextstep.action("quality", quality) == (
        "simplify grow in crissp/x.py (split it, remove the copy): crissp/x.py::grow grew more complex: 19; never "
        "accept the numbers to get green"
    )
    assert nextstep.action("deploy", "it broke\n") == (
        "stop and ask the product owner: crissp found no one place to fix (results/deploy.log)"
    )


def test_two_failed_tries_in_a_row_say_stop_and_a_pass_clears_them(tmp_path):
    assert nextstep.strike(tmp_path, "unit", ok=False) == 1
    assert nextstep.said("unit", "", 1) == [
        "  Next: stop and ask the product owner: crissp found no one place to fix (results/unit.log)"
    ]
    assert nextstep.strike(tmp_path, "unit", ok=False) == 2
    assert "!! unit failed 2 times in a row: stop, and ask the product owner" in nextstep.said("unit", "", 2)[1]
    assert nextstep.strike(tmp_path, "lint", ok=False) == 1  # each step its own
    assert nextstep.strike(tmp_path, "unit", ok=True) == 0
    assert nextstep.strike(tmp_path, "unit", ok=False) == 1
    (tmp_path / nextstep.STRIKES).write_text('{"unit": "x"}')
    assert nextstep.strike(tmp_path, "unit", ok=False) == 1
    (tmp_path / nextstep.STRIKES).write_text("[1]")
    assert nextstep.strike(tmp_path, "unit", ok=False) == 1
    (tmp_path / nextstep.STRIKES).write_text("not json")
    assert nextstep.strike(tmp_path, "unit", ok=False) == 1


def test_the_run_says_the_next_action_under_a_failed_step(tmp_path, capsys):
    (tmp_path / "unit.log").write_text("FAILED tests/test_a.py::test_b\n")
    run.say_next({"key": "unit", "status": "failed"}, tmp_path, sys.stdout)
    assert capsys.readouterr().out == (
        "  Next: make test_b in tests/test_a.py pass: fix the code, never the test, the lint or the gate's settings "
        "(results/unit.log says why)\n"
    )
    run.say_next({"key": "lint", "status": "failed"}, tmp_path, sys.stdout)  # no log at all
    assert "stop and ask" in capsys.readouterr().out
    run.say_next({"key": "unit", "status": "passed"}, tmp_path, sys.stdout)
    assert capsys.readouterr().out == ""
