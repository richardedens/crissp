"""F-153: a project switches one lint rule off with a reason, as it accepts a risk: crissp/testsuite/lint-exceptions.json
({"exceptions": [{"rule", "why", "by", "since"}]}). Its findings are not counted, every run says how many there were,
and the dashboard lists the rules that are off: never silent. An incomplete entry is red and switches nothing off."""

import json
import sys
from pathlib import Path

import pytest
from test_lint_ratchet import lint

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import lint_ratchet

AUTOFOCUS = {
    "rule": "jsx-a11y/no-autofocus",
    "why": "a dialog focuses its first field on purpose",
    "by": "the product owner",
    "since": "2026-11-28",
}


@pytest.fixture
def shop(tmp_path):
    front = tmp_path / "app/frontend/src"
    front.mkdir(parents=True)
    (front / "dialog.jsx").write_text("x\n")
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    return tmp_path


def exceptions(root: Path, entries, approve: bool = True) -> None:
    """The file, and (F-176) the product owner's approval of it, as `crissp approve` records it."""
    path = root / lint_ratchet.EXCEPTIONS
    path.write_text(json.dumps({"exceptions": entries}))
    if approve:
        lint_ratchet.gatekeep.record(root, [(lint_ratchet.EXCEPTIONS, path.read_bytes())], "ok", "Owner")


FOUND = {"src/dialog.jsx": ["jsx-a11y/no-autofocus", "jsx-a11y/no-autofocus"]}


def test_a_rule_switched_off_with_a_reason_is_not_counted_and_the_run_says_so(shop, capsys):
    assert lint(shop, FOUND) == 1
    capsys.readouterr()
    exceptions(shop, [AUTOFOCUS])
    assert lint(shop, FOUND) == 0
    out = capsys.readouterr().out
    assert (
        "jsx-a11y/no-autofocus is off (crissp/testsuite/lint-exceptions.json): a dialog focuses its first field on "
        "purpose (the product owner, since 2026-11-28); 2 not counted"
    ) in out
    assert lint(shop, {"src/dialog.jsx": ["jsx-a11y/no-autofocus", "no-undef"]}) == 1  # the other rules still count


@pytest.mark.parametrize(
    "entries, problem",
    [
        ([{**AUTOFOCUS, "why": " "}], "exception 1 lacks why, so it switches nothing off"),
        (["jsx-a11y/no-autofocus"], "exception 1 lacks rule, why, by, since"),
        ([{**AUTOFOCUS, "since": "last week"}], "exception 1 (jsx-a11y/no-autofocus): since is a date, YYYY-MM-DD"),
    ],
)
def test_an_incomplete_exception_is_red_and_switches_nothing_off(shop, capsys, entries, problem):
    exceptions(shop, entries)
    assert lint(shop, FOUND) == 1
    out = capsys.readouterr().out
    assert problem in out and "Found 2 errors." in out


def test_a_broken_exceptions_file_is_red(shop, capsys):
    (shop / lint_ratchet.EXCEPTIONS).write_text("{")
    assert lint(shop, {}) == 1
    assert "lint-exceptions.json is not JSON" in capsys.readouterr().out
    (shop / lint_ratchet.EXCEPTIONS).write_text('{"exceptions": {}}')
    assert lint(shop, {}) == 1
    assert 'go in a list, "exceptions"' in capsys.readouterr().out
    assert lint_ratchet.exceptions(shop / "elsewhere") == ([], [])


def test_an_exception_holds_only_as_the_product_owner_approved_it(shop):
    """F-176: lint-exceptions.json is the one allow list, and only as approved (`crissp approve`, at a terminal)."""
    exceptions(shop, [AUTOFOCUS], approve=False)
    assert lint_ratchet.exceptions(shop) == (
        [],
        [
            f"{lint_ratchet.EXCEPTIONS} is not approved as it is now: it switches nothing off until the product owner "
            f'runs `crissp approve {lint_ratchet.EXCEPTIONS} --why "..."` at a terminal'
        ],
    )


def test_suppression_comments_do_nothing_and_the_approved_exceptions_are_the_tools_own(shop, capsys):
    """F-176: ruff gets the approved ruff rules as per-file ignores (its # noqa is ignored); coverage leaves out only
    the approved lines (its pragma is ignored)."""
    s101 = {**AUTOFOCUS, "rule": "S101", "file": "app/backend/checks/*.py"}
    cover = {**AUTOFOCUS, "rule": "no cover", "match": r"^def browser_only\("}
    exceptions(shop, [AUTOFOCUS, s101, {**AUTOFOCUS, "rule": "E501"}, cover])
    assert lint_ratchet.ruff_args(shop) == [
        "--extend-per-file-ignores",
        "app/backend/checks/*.py:S101",
        "--extend-per-file-ignores",
        "**:E501",
    ]
    assert lint_ratchet.coverage_excludes(shop) == [r"^def browser_only\("]
    env = {"CRISSP_ROOT": str(shop)}
    assert lint_ratchet.main(["coverage-excludes"], env) == 0 and capsys.readouterr().out == "^def browser_only\\(\n"
    assert lint_ratchet.main(["ruff-args"], env) == 0 and "S101" in capsys.readouterr().out
    assert lint_ratchet.main([], env) == 2 and "usage" in capsys.readouterr().out
