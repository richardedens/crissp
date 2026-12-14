"""Red first, proven, with no false pass (lib/test_first.py red_first and verdict, E11-F11-02): a new test counts as red
first only when it is green at HEAD and red at the base, each run in a temporary worktree of its own by the project's
own runner (the test folder's venv python, node_modules/.bin), never sys.executable, uv run or npx. Real git, real
pytest behind a stand-in .venv/bin/python that writes down how it was run, and a stand-in vitest."""

import json
import sys
from pathlib import Path

import pytest
from first_kit import FEE, TEST_FEE, TEST_ORDERS, calls, commit, files, refusal, script, shop, state, suites, venv

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import test_first


@pytest.fixture
def project(tmp_path):
    """The shop with its own venv (setup.venvs: app/backend); (root, its base commit, the venv's log)."""
    root, log = tmp_path / "project", tmp_path / "python.log"
    base = shop(root)
    venv(root / "app/backend", log)
    return root, base, log


def test_verdict_names_proven_never_red_and_could_not_be_run():
    """covers: E11-F11-02/AC-2, E11-F11-02/AC-3, E11-F11-02/AC-1"""
    assert test_first.verdict(True, False) in (None, "", "proven")
    assert test_first.verdict(True, True) == "was never red"
    assert "could not be run" in test_first.verdict(False, False)
    assert "could not be run" in test_first.verdict(False, True)


def test_a_new_test_that_cannot_run_anywhere_for_a_missing_dependency_is_named_not_passed(project):
    """covers: E11-F11-02/AC-1, E11-F11-02/AC-6 (the false pass of 030cdb4: red at the base on import counted as red
    first)"""
    root, base, _ = project
    files(
        root,
        {"app/backend/tests/test_dep.py": "import crissp_absent_dependency\n\n\ndef test_uses_it():\n    assert 1\n"},
    )
    commit(root)
    said = test_first.red_first(root, base)
    assert said, "a test that could not run at HEAD passed the check"
    assert any(refusal(line, "app/backend/tests/test_dep.py") for line in said), said
    why = [line.split("could not be run at HEAD: ", 1)[1] for line in said if "could not be run at HEAD: " in line]
    assert why and why[0].strip(" ."), said


def test_a_new_test_green_at_head_and_red_at_the_base_passes_with_no_line(project):
    """covers: E11-F11-02/AC-2"""
    root, base, _ = project
    files(root, {"app/backend/shop/orders.py": (root / "app/backend/shop/orders.py").read_text() + FEE})
    files(root, {"app/backend/tests/test_fee.py": TEST_FEE})
    commit(root)
    assert test_first.red_first(root, base) == []


def test_a_new_test_green_at_both_is_named_was_never_red(project):
    """covers: E11-F11-02/AC-3, E11-F11-02/AC-6"""
    root, base, _ = project
    files(root, {"app/backend/tests/test_orders.py": TEST_ORDERS + "\n\ndef test_again():\n    assert total(0) == 1\n"})
    commit(root)
    said = test_first.red_first(root, base)
    assert len(said) == 1 and "was never red" in said[0], said
    assert refusal(said[0], "app/backend/tests/test_orders.py::test_again"), said


def test_pytest_runs_on_the_folders_own_venv_head_and_base_each_in_a_temporary_worktree(project):
    """covers: E11-F11-02/AC-4 (the venv's python, never sys.executable or uv run; HEAD and base each in a worktree of
    its own, gone afterwards)"""
    root, base, log = project
    files(root, {"app/backend/shop/orders.py": (root / "app/backend/shop/orders.py").read_text() + FEE})
    files(root, {"app/backend/tests/test_fee.py": TEST_FEE})
    commit(root)
    test_first.red_first(root, base)
    ran = calls(log)
    assert ran, "the venv's python never ran: pytest ran on another Python"
    assert all("-m pytest" in args for _, args in ran), ran
    where = {Path(cwd) for cwd, _ in ran}
    assert len(where) >= 2, f"HEAD and the base were not each run in a worktree of their own: {where}"
    assert not any(w.is_relative_to(root) or w.exists() for w in where), where


def test_without_a_venv_the_test_could_not_be_run_naming_setup_venvs(tmp_path):
    """covers: E11-F11-02/AC-4"""
    root = tmp_path / "project"
    base = shop(root, venvs=())
    files(root, {"app/backend/shop/orders.py": (root / "app/backend/shop/orders.py").read_text() + FEE})
    files(root, {"app/backend/tests/test_fee.py": TEST_FEE})
    commit(root)
    said = test_first.red_first(root, base)
    assert any("could not be run" in line and "setup.venvs" in line for line in said), said


PRICE = "export function price(a: number) {\n  return a + 1;\n}\n"
TEST_PRICE = 'import { it, expect } from "vitest";\nimport { fee } from "./price";\nit("costs five", () => {});\n'


def _frontend(root: Path) -> str:
    """A TypeScript package with vitest in a new repository; its first commit."""
    shop(root)  # the backend too: one project
    files(
        root,
        {
            "app/frontend/package.json": json.dumps({"devDependencies": {"vitest": "2"}}),
            "app/frontend/src/price.ts": PRICE,
        },
    )
    return commit(root)


def _fee_test(root: Path) -> None:
    files(root, {"app/frontend/src/price.ts": PRICE + "export const fee = () => 5;\n"})
    files(root, {"app/frontend/src/fee.test.ts": TEST_PRICE})
    commit(root)


def test_vitest_runs_through_the_packages_node_modules_bin_never_npx(tmp_path, monkeypatch):
    """covers: E11-F11-02/AC-5"""
    root, log, npx = tmp_path / "project", tmp_path / "vitest.log", tmp_path / "npx.log"
    base = _frontend(root)
    record = f'printf \'%s|%s\\n\' "$PWD" "$*" >> "{log}"\n'
    script(root / "app/frontend/node_modules/.bin/vitest", record + "grep -q fee src/price.ts\n")
    script(tmp_path / "bin/npx", f'echo "$*" >> "{npx}"\nexit 1\n')
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:/usr/bin:/bin")
    _fee_test(root)
    said = test_first.red_first(root, base)
    assert not npx.exists(), f"npx ran: {npx.read_text()}"
    ran = calls(log)
    assert ran and all("src/fee.test.ts" in args and "-t" in args for _, args in ran), ran
    assert said == []


def test_without_node_modules_the_test_could_not_be_run_npm_ci_in_its_folder(tmp_path):
    """covers: E11-F11-02/AC-5"""
    root = tmp_path / "project"
    base = _frontend(root)
    _fee_test(root)
    said = test_first.red_first(root, base)
    assert any("could not be run" in line and "npm ci in app/frontend" in line for line in said), said


def test_the_repository_is_left_as_it_was_whatever_the_outcome(tmp_path):
    """covers: E11-F11-02/AC-8 (a run error, a test that could not be run, and a proven one)"""
    root, log = tmp_path / "project", tmp_path / "python.log"
    base = shop(root)
    files(root, {"app/backend/shop/orders.py": (root / "app/backend/shop/orders.py").read_text() + FEE})
    files(root, {"app/backend/tests/test_fee.py": TEST_FEE})
    commit(root)
    before = state(root)
    for exit_code in (4, 1, None):
        venv(root / "app/backend", log, exit_code)
        test_first.red_first(root, base)
        assert state(root) == before, f"after a run that exits {exit_code}"
    files(root, {"crissp/testsuite/suites.json": suites([])})  # no venv at all: not run
    test_first.red_first(root, base)
    assert state(root)[0] == before[0]
