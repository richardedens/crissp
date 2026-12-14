"""The parts of test first, proven (E11-F10-13): the functions of the code (lib/test_first_units.py), the test cases
and their expectations (lib/test_first_cases.py), what reaches what and the base's worktree (lib/test_first_tree.py),
and the runners (lib/test_first_run.py: one real pytest run, the rest stood in)."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from first_kit import calls, venv
from gitrepo import git

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import test_first_cases as cases
import test_first_run as run
import test_first_tree as trees
import test_first_units as units

CONF = {"paths": ["app"]}


def write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def commit(root: Path) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "x")
    return git(root, "rev-parse", "HEAD").strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q")
    return tmp_path


# --- the code's functions ---


def test_a_python_function_is_its_content_without_name_layout_comments_or_docstring():
    one = units.python_units('def price(a):\n    """Doc."""\n    return a + 1\n')
    two = units.python_units("def total(a):  # a comment\n    return (a +\n            1)\n")
    assert list(one) == ["price"] and one["price"] == two["total"]
    assert units.python_units("class Shop:\n    async def pay(self):\n        pass\n    x = 1\n") == {
        "Shop.pay": units.python_units("async def pay(self):\n    pass\n")["pay"]
    }
    assert units.python_units("def broken(:\n") == {}
    assert units.python_units("def f(a) -> int:\n    return a\n") != units.python_units("def f(a):\n    return a\n")


def test_a_frontend_function_is_its_tokens_without_its_name():
    found = units.units("app/a.ts", "export function price(a: number) { return a + 1 } // x\nconst x = 1;\n")
    assert list(found) == ["price"]
    arrow = units.units("app/A.tsx", "export const Total = (a) => {\n  return a + 1\n}\n")
    assert list(arrow) == ["Total"]
    assert units.units("app/a.css", "a { color: red }") == {}


def test_changed_names_new_and_changed_functions_but_not_a_move_or_a_rename():
    old = b"def price(a):\n    return a\n\n\ndef tax(a):\n    return a * 2\n"
    new = b"def price(a):\n    return a + 1\n\n\ndef levy(a):\n    return a * 2\n\n\ndef fee(a):\n    return 3\n"
    found = units.changed([("app/shop.py", old, new)], CONF)
    assert found == [units.Changed("app/shop.py", "price", False), units.Changed("app/shop.py", "fee", True)]
    moved = [("app/shop.py", old, None), ("app/money.py", None, old)]  # moved to another file: no change
    assert units.changed(moved, CONF) == []
    assert units.changed([("app/tests/test_x.py", None, new), ("docs/a.md", None, b"x")], CONF) == []
    assert units.changed([("app/shop.py", old, old)], CONF) == []


# --- the test cases ---


def test_which_files_are_tests():
    assert cases.python_test("app/tests/test_a.py") and cases.python_test("a_test.py")
    assert not cases.python_test("app/tests/conftest.py") and not cases.python_test("test_a.txt")
    assert cases.frontend_test("src/a.test.ts") and cases.frontend_test("src/__tests__/a.tsx")
    assert cases.frontend_test("e2e/a.spec.js") and not cases.frontend_test("src/a.ts")
    assert not cases.frontend_test("src/a.test.css")
    assert cases.side("app/tests/helpers.py") and cases.side("app/conftest.py") and cases.side("src/a.test.ts")
    assert not cases.side("app/shop.py")


PYTEST = '''
import pytest


@pytest.mark.parametrize("a, b", [(1, 2), (2, 3)])
def test_add(a, b):
    """Doc."""
    assert a + 1 == b


def test_raises():
    with pytest.raises(ValueError):
        int("x")
    assert 1 == pytest.approx(1.0)
    helper(1)


class TestShop:
    def test_pay(self):
        self.assertEqual(1, 1)

    def helper(self):
        assert False


class Other:
    def test_not(self):
        pass


def helper(a):
    assert a
'''


def test_pytest_cases_with_their_assertions_and_parametrized_values():
    found = cases.cases("tests/test_a.py", PYTEST)
    assert list(found) == ["test_add", "test_raises", "TestShop::test_pay"]
    assert len(found["test_add"].params) == 2 and found["test_add"].params[0].startswith("0:Tuple")
    assert len(found["test_add"].expects) == 1 and found["test_add"].expects[0].startswith("Assert")
    assert len(found["test_raises"].expects) == 3  # raises, the assert, approx; not the helper's call
    assert len(found["TestShop::test_pay"].expects) == 1
    assert cases.python_cases("def test_(:\n") == {}
    single = cases.python_cases('@pytest.mark.parametrize("a", VALUES)\n@other(1, 2)\ndef test_a(a):\n    pass\n')
    assert len(single["test_a"].params) == 1
    assert cases.cases("src/a.ts", "test('a', () => {})") == {}


VITEST = """
import { describe, expect, it, test } from "vitest";

describe("price", () => {
  it("adds one", () => {
    expect(price(1)).toBe(2);
    expect.assertions(1);
  });
  describe.only("of none", () => {
    test("is zero", async () => {
      await expect(price(0)).resolves.toEqual(0)
      assert.equal(1, 1);
      foo.expect(1);
    });
  });
});

test.each([[1, 2], [2, 3]])("adds %s", (a, b) => expect(price(a)).toBe(b));
it.each`a | b`("tagged $a", () => {});
it.skipIf(true)("skipped", () => {});
cy.test("not a head", () => {});
test(name, () => {});
test.todo
"""


def test_vitest_and_jest_cases_with_their_describes_expect_chains_and_each_rows():
    found = cases.cases("src/price.test.ts", VITEST)
    assert list(found) == ["price adds one", "price of none is zero", "adds %s", "tagged $a", "skipped"]
    assert found["price adds one"].expects == (
        "name:expect punct:( name:price punct:( number:1 punct:) punct:) punct:. name:toBe punct:( number:2 punct:)",
        "name:expect punct:. name:assertions punct:( number:1 punct:)",
    )
    assert len(found["price of none is zero"].expects) == 2  # expect(...).resolves.toEqual(...), assert.equal(...)
    assert found["adds %s"].params == (
        "punct:[ number:1 punct:, number:2 punct:]",
        "punct:[ number:2 punct:, number:3 punct:]",
    )
    assert found["tagged $a"].params == ("a | b",)
    assert cases.frontend_cases("a.test.js", "test.each(1, 2)('x', () => {})")["x"].params == ("number:1", "number:2")
    assert cases.frontend_cases("a.test.js", "test.each()('x', () => {})")["x"].params == ()
    assert cases.frontend_cases("a.test.js", "expect") == {}
    assert cases._expects(units.tokens("a.test.js", "expect(1)"), 0, 4) == ("name:expect punct:( number:1 punct:)",)


def test_altered_and_added_cases():
    old = cases.Case("a", ("x",), ("1", "2"))
    assert not cases.altered(old, cases.Case("a", ("x",), ("1", "2", "3")))  # one more value: added, not altered
    assert cases.altered(old, cases.Case("a", ("y",), ("1", "2")))
    assert cases.altered(old, cases.Case("a", ("x",), ("1", "3")))
    before = "@pytest.mark.parametrize('a', [1])\ndef test_a(a):\n    assert a\n\n\ndef test_b():\n    assert 1\n"
    after = before.replace("[1]", "[1, 2]") + "\n\ndef test_c():\n    assert 2\n"
    changes = [("tests/test_x.py", before.encode(), after.encode()), ("tests/test_y.py", b"", None)]
    assert cases.added(changes) == [
        cases.Added("tests/test_x.py", "test_c"),
        cases.Added("tests/test_x.py", "test_a", True),
    ]
    assert cases.added([("tests/test_x.py", b"x", b"x")]) == []


# --- what reaches what ---


def test_python_imports_and_the_names_a_file_is_imported_by():
    source = "import a.b\nfrom c import d\nfrom . import e\nfrom ..f import g\nfrom .h import i\n"
    assert trees.python_imports("x/y/test_z.py", source) == {
        "a.b",
        "c",
        "c.d",
        "x.y",
        "x.y.e",
        "x.f",
        "x.f.g",
        "x.y.h",
        "x.y.h.i",
    }
    assert trees.python_imports("t.py", "def (:") == set()
    assert trees._python_names("app/shop/orders.py") == {"app.shop.orders", "shop.orders", "orders"}
    assert trees._python_names("app/shop/__init__.py") == {"app.shop", "shop"}


def test_a_tree_reads_a_commit_and_lays_changes_over_it(repo):
    assert trees.Tree.at(repo, "HEAD").texts == {}  # no commit yet
    write(repo / "app/backend/shop/__init__.py", "")
    write(repo / "app/backend/shop/orders.py", "from shop import money\n")
    write(repo / "app/backend/shop/money.py", "X = 1\n")
    write(repo / "app/backend/tests/test_orders.py", "from shop.orders import total\n")
    write(repo / "app/frontend/package.json", "{}")
    write(repo / "app/frontend/src/price.ts", "import { x } from './util';\nexport const p = 1;\n")
    write(repo / "app/frontend/src/util.ts", "export const x = 1;\n")
    write(repo / "app/frontend/src/price.test.ts", "import { p } from './price';\n")
    write(repo / "README.md", "# x\n")
    commit(repo)
    tree = trees.Tree.at(repo, "HEAD")
    assert "README.md" not in tree.texts and tree.texts["app/backend/shop/money.py"] == "X = 1\n"
    assert tree.tests() == ["app/backend/tests/test_orders.py", "app/frontend/src/price.test.ts"]
    assert tree.reached(["app/backend/tests/test_orders.py"]) == {
        "app/backend/tests/test_orders.py",
        "app/backend/shop/orders.py",
        "app/backend/shop/__init__.py",
        "app/backend/shop/money.py",
    }
    assert tree.reached(["app/frontend/src/price.test.ts", "gone.ts"]) == {
        "app/frontend/src/price.test.ts",
        "app/frontend/src/price.ts",
        "app/frontend/src/util.ts",
    }
    assert tree.imports("app/frontend/package.json") == set()
    assert tree.imports("app/frontend/src/price.ts") == {"app/frontend/src/util.ts"}  # asked again: read once
    assert tree.reached(["app/frontend/src/util.ts", "app/frontend/src/util.ts"]) == {"app/frontend/src/util.ts"}
    assert tree.package("app/frontend/src/price.ts") == "app/frontend" and tree.package("app/backend/x.py") == ""
    over = tree.over([("app/frontend/src/util.ts", b"", None), ("app/new.py", None, b"Y = 2\n"), ("a.md", None, b"x")])
    assert (
        "app/frontend/src/util.ts" not in over.texts
        and over.texts["app/new.py"] == "Y = 2\n"
        and "a.md" not in over.texts
    )
    assert trees._batch(b"HEAD:a missing\n", ["a"]) == {}


def test_the_worktree_of_a_commit_is_temporary_and_leaves_nothing(repo):
    write(repo / "a.py", "A = 1\n")
    first = commit(repo)
    write(repo / "a.py", "A = 2\n")
    commit(repo)
    with trees.worktree(repo, first) as tree:
        assert (tree / "a.py").read_text() == "A = 1\n"
        (tree / "made.txt").write_text("x")
    assert not tree.exists() and not tree.parent.exists()
    assert git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1
    assert git(repo, "status", "--porcelain") == ""
    with pytest.raises(trees.TreeError, match="no worktree of nothing"):
        trees.worktree(repo, "nothing").__enter__()
    assert git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1


# --- the runners ---


def test_a_vitest_or_jest_name_becomes_an_exact_pattern():
    assert run.pattern("price adds one") == r"^price\ adds\ one$"
    assert run.pattern("adds %s (x)") == r"^adds\ .*\ \(x\)$"
    assert run.pattern("tagged $a and ${b.c}") == r"^tagged\ .*\ and\ .*$"


def test_which_runner_a_frontend_test_is_for():
    assert run.tool("{}", "import { test } from '@playwright/test'") == "e2e"
    assert run.tool(json.dumps({"devDependencies": {"vitest": "1"}}), "") == "vitest"
    assert run.tool(json.dumps({"dependencies": {"jest": "1"}}), "") == "jest"
    assert run.tool("{}", 'import { it } from "vitest"') == "vitest"
    assert run.tool("not json", "") is None and run.tool("[]", "") is None


def test_the_folder_a_runner_starts_in(tmp_path):
    write(tmp_path / "app/backend/pyproject.toml", "")
    assert run.folder(tmp_path, "app/backend/tests/test_a.py", run.INI) == tmp_path / "app/backend"
    assert run.folder(tmp_path, "app/frontend/a.test.ts", ("package.json",)) == tmp_path


def test_a_real_pytest_run_and_collection_on_the_folders_venv(tmp_path):
    """covers: E11-F11-02/AC-4 (pytest through the Runner's python: the folder's venv, here one that is this Python)"""
    write(tmp_path / "pyproject.toml", "")
    write(tmp_path / "src/calc.py", "def one():\n    return 1\n")
    write(
        tmp_path / "tests/test_calc.py",
        "import pytest\nfrom calc import one\n\n\n@pytest.mark.parametrize('a', [1, 2])\ndef test_one(a):\n"
        "    assert one() == a\n\n\ndef test_skip():\n    pytest.skip('x')\n",
    )
    log = tmp_path / "python.log"
    python = venv(tmp_path, log)
    runner = run.Runner("pytest", (str(python), "-m", "pytest"), ".")
    nodes = ["tests/test_calc.py::test_one", "tests/test_calc.py::test_skip"]
    assert run.collect_pytest(tmp_path, runner, nodes) == {
        "tests/test_calc.py::test_one[1]",
        "tests/test_calc.py::test_one[2]",
        nodes[1],
    }
    assert run.run_pytest(tmp_path, runner, nodes) == {
        "tests/test_calc.py::test_one[1]": True,
        "tests/test_calc.py::test_one[2]": False,
        nodes[1]: False,
    }
    assert run.run_pytest(tmp_path, runner, ["tests/test_calc.py::test_none"]) == {}
    write(tmp_path / "tests/test_broken.py", "from calc import two\n\n\ndef test_two():\n    assert two()\n")
    assert run.run_pytest(tmp_path, runner, ["tests/test_broken.py::test_two"]) == {}  # not collected there
    with pytest.raises(run.RunError, match="pytest could not run"):
        run.run_pytest(tmp_path, runner, ["tests/test_none.py::test_none"])
    assert len(calls(log)) == 5 and all(args.startswith("-m pytest") for _, args in calls(log))


VITEST_RUNNER = run.Runner("vitest", ("/project/node_modules/.bin/vitest", "run"), "app/frontend")
JEST_RUNNER = run.Runner("jest", ("/project/node_modules/.bin/jest",), "app/frontend")


def test_a_run_that_cannot_be_made_is_said(monkeypatch, tmp_path):
    """covers: E11-F11-02/AC-5 (through node_modules/.bin, never npx), E11-F11-02/AC-10 (no git variable reaches a
    run), E11-F11-02/AC-1 (a run that cannot be made is a RunError, never a pass)"""

    def slow(*a, **k):
        raise subprocess.TimeoutExpired("x", 1)

    monkeypatch.setattr(run.subprocess, "run", slow)
    with pytest.raises(run.RunError, match="took over"):
        run._run([VITEST_RUNNER.argv[0], "a.test.ts"], tmp_path, 1, {})

    def absent(*a, **k):
        raise FileNotFoundError("not there")

    monkeypatch.setattr(run.subprocess, "run", absent)
    with pytest.raises(run.RunError, match=re.escape("/project/node_modules/.bin/vitest could not start")):
        run.REAL.vitest(tmp_path, VITEST_RUNNER, "a.test.ts", "^a$")
    seen = []
    monkeypatch.setattr(
        run.subprocess, "run", lambda argv, **k: seen.append((argv, k["env"])) or subprocess.CompletedProcess(argv, 1)
    )
    monkeypatch.setenv("GIT_DIR", "/repo/.git")
    monkeypatch.setenv("GIT_INDEX_FILE", "/repo/.git/index")
    assert run.REAL.jest(tmp_path, JEST_RUNNER, "a.test.ts", "^a$") is False
    assert run.REAL.vitest(tmp_path, VITEST_RUNNER, "a.test.ts", "^a$") is False
    assert [argv for argv, _ in seen] == [
        ["/project/node_modules/.bin/jest", "a.test.ts", "-t", "^a$"],
        ["/project/node_modules/.bin/vitest", "run", "a.test.ts", "-t", "^a$"],
    ]
    assert all(env["CI"] == "1" and not [n for n in env if n.startswith("GIT_")] for _, env in seen)
    said = subprocess.CompletedProcess([], 0, "", "No module named pytest")
    monkeypatch.setattr(run.subprocess, "run", lambda argv, **k: said)
    with pytest.raises(run.RunError, match="exit 0"):
        run.collect_pytest(tmp_path, run.Runner("pytest", ("/project/.venv/bin/python", "-m", "pytest"), "."), [])


def test_the_base_code_comes_first_on_the_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PYTHONPATH", "/elsewhere")
    assert run._env(tmp_path)["PYTHONPATH"].split(":") == [str(tmp_path), "/elsewhere"]
    (tmp_path / "src").mkdir()
    monkeypatch.delenv("PYTHONPATH")
    assert run._env(tmp_path)["PYTHONPATH"].split(":") == [str(tmp_path), str(tmp_path / "src")]
