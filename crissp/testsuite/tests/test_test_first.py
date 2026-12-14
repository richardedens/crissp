"""Test first, proven (lib/test_first.py, E11-F10-13): a new test must fail on the code before the change (AC-1), changed
code needs a test that held it before or a new one that reaches it (AC-2), and an existing test's expectations change
apart from the code it reaches unless the product owner approved them (AC-3), for pytest and for vitest and jest
(AC-4), in a temporary worktree that leaves nothing behind (AC-5). Fixture repositories with a tiny Python package and a
tiny TypeScript package; the runners stood in, and one real pytest run."""

import contextlib
import json
import sys
from pathlib import Path

import pytest
from gitrepo import git

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import approved_tests
import gatekeep
import test_first
import test_first_run

ORDERS = "def total(a):\n    return a + 1\n\n\ndef tax(a):\n    return a * 2\n"
TEST_ORDERS = "from shop.orders import total\n\n\ndef test_total():\n    assert total(1) == 2\n"
PRICE = "export function price(a: number) {\n  return a + 1;\n}\n"
TEST_PRICE = (
    'import { expect, it } from "vitest";\nimport { price } from "./price";\n\n'
    'it("adds one", () => {\n  expect(price(1)).toBe(2);\n});\n'
)


def write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def commit(root: Path) -> str:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "x")
    return git(root, "rev-parse", "HEAD").strip()


def files(root: Path, made: dict[str, str]) -> None:
    for rel, content in made.items():
        write(root / rel, content)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q")
    files(
        root,
        {
            "crissp/testsuite/suites.json": json.dumps({"audit": {"quality": {"paths": ["app"]}}}),
            "app/backend/pyproject.toml": "",
            "app/backend/shop/__init__.py": "",
            "app/backend/shop/orders.py": ORDERS,
            "app/backend/shop/stock.py": "def left(a):\n    return a\n",
            "app/backend/tests/test_orders.py": TEST_ORDERS,
            "app/frontend/package.json": json.dumps({"devDependencies": {"vitest": "2"}}),
            "app/frontend/src/price.ts": PRICE,
            "app/frontend/src/cart.ts": "export const cart = (a) => a;\n",
            "app/frontend/src/price.test.ts": TEST_PRICE,
        },
    )
    commit(root)
    return root


def staged(root: Path, made: dict[str, str]) -> list:
    files(root, made)
    git(root, "add", "-A")
    return gatekeep.staged(root)


NONE = test_first.Reach(frontend=lambda root, base, rels: set())


# --- rule 2: a change has a test ---


def test_changed_code_no_test_reached_is_named_pin_it_first(repo):  # AC-2, AC-4
    changes = staged(
        repo,
        {
            "app/backend/shop/stock.py": "def left(a):\n    return a - 1\n\n\ndef right(a):\n    return a * 3\n",
            "app/frontend/src/cart.ts": "export const cart = (a) => a + 1;\n",
        },
    )
    assert test_first.structural(repo, changes, reach=NONE) == [
        "app/backend/shop/stock.py::left changed and no test reached it before: pin it first (a test of what it did, "
        "green on the code before, in a commit of its own), then change it.",
        "app/backend/shop/stock.py::right is new and no test reaches it: write its test first, one that fails without it.",
        "app/frontend/src/cart.ts::cart changed and no test reached it before: pin it first (a test of what it did, "
        "green on the code before, in a commit of its own), then change it.",
    ]
    asked = []
    covered = test_first.Reach(frontend=lambda root, base, rels: asked.append(rels) or {"app/frontend/src/cart.ts"})
    assert len(test_first.structural(repo, changes, reach=covered)) == 2  # refactor_covered found its test
    assert asked == [["app/frontend/src/cart.ts"]]


def test_changed_code_a_test_reached_before_or_a_new_test_reaches_passes(repo):  # AC-2, AC-4
    held = staged(
        repo,
        {
            "app/backend/shop/orders.py": ORDERS.replace("a + 1", "a + 2"),
            "app/frontend/src/price.ts": PRICE.replace("1", "2"),
        },
    )
    assert test_first.structural(repo, held, reach=NONE) == []
    git(repo, "reset", "-q", "--hard")
    fresh = staged(
        repo,
        {
            "app/backend/shop/stock.py": "def left(a):\n    return a - 1\n",
            "app/backend/tests/test_stock.py": "from shop.stock import left\n\n\ndef test_left():\n    assert left(1) == 0\n",
            "app/frontend/src/cart.ts": "export const cart = (a) => a + 1;\n",
            "app/frontend/src/cart.test.ts": 'import { cart } from "./cart";\nit("adds", () => expect(cart(1)).toBe(2));\n',
        },
    )
    assert test_first.structural(repo, fresh, reach=NONE) == []


def test_a_pure_move_or_rename_is_no_change(repo):
    moved = ORDERS.replace("def tax", "def levy")
    changes = staged(
        repo,
        {
            "app/backend/shop/stock.py": "def left(a):\n    return a\n\n\ndef total(a):\n    return a + 1\n",
            "app/backend/shop/orders.py": moved,
        },
    )
    assert test_first.structural(repo, changes, reach=NONE) == []


def test_no_tests_at_all_or_only_docs_gives_nothing(tmp_path):
    git(tmp_path, "init", "-q")
    files(tmp_path, {"crissp/testsuite/suites.json": "{}", "app/a.py": "def a():\n    return 1\n"})
    commit(tmp_path)
    assert test_first.structural(tmp_path, staged(tmp_path, {"app/a.py": "def a():\n    return 2\n"})) == []
    assert test_first.structural(tmp_path, staged(tmp_path, {"README.md": "# a\n"})) == []


# --- rule 3: tests apart from the code ---


def test_an_existing_tests_expectations_changed_with_its_code_is_named(repo):  # AC-3, AC-4
    changes = staged(
        repo,
        {
            "app/backend/shop/orders.py": ORDERS.replace("a + 1", "a + 2"),
            "app/backend/tests/test_orders.py": TEST_ORDERS.replace("== 2", "== 3"),
            "app/frontend/src/price.ts": PRICE.replace("a + 1", "a + 2"),
            "app/frontend/src/price.test.ts": TEST_PRICE.replace("toBe(2)", "toBe(3)"),
        },
    )
    said = test_first.structural(repo, changes, reach=NONE)
    assert said == [
        "app/backend/tests/test_orders.py::test_total: its expectations changed together with the code it reaches "
        "(app/backend/shop/orders.py): change a test apart from the code (in a commit of its own, red against the "
        "code), or have the product owner approve its new content.",
        "app/frontend/src/price.test.ts::adds one: its expectations changed together with the code it reaches "
        "(app/frontend/src/price.ts): change a test apart from the code (in a commit of its own, red against the "
        "code), or have the product owner approve its new content.",
    ]


def test_an_approved_test_a_new_test_or_a_test_changed_alone_passes(repo):  # AC-3
    new_test = TEST_ORDERS.replace("== 2", "== 3")
    approval = {
        "kind": "test",
        "path": "app/backend/tests/test_orders.py",
        "sha256": approved_tests.digest(new_test.encode()),
    }
    changes = staged(
        repo,
        {
            "app/backend/shop/orders.py": ORDERS.replace("a + 1", "a + 2"),
            "app/backend/tests/test_orders.py": new_test,
            "app/backend/tests/test_more.py": TEST_ORDERS,
            "crissp/testsuite/approvals.json": json.dumps({"approvals": [approval]}),
        },
    )
    assert test_first.structural(repo, changes, reach=NONE) == []
    git(repo, "reset", "-q", "--hard")
    alone = staged(repo, {"app/backend/tests/test_orders.py": TEST_ORDERS.replace("== 2", "== 3")})
    assert test_first.structural(repo, alone, reach=NONE) == []
    other = staged(
        repo, {"app/backend/shop/stock.py": "def left(a):\n    return a - 1\n"}
    )  # code its test does not reach
    assert [line for line in test_first.structural(repo, other, reach=NONE) if "expectations" in line] == []


def test_a_snapshot_changed_with_the_code_it_reaches_is_named(repo):
    files(repo, {"app/frontend/src/__snapshots__/price.test.ts.snap": "a", "app/frontend/__snapshots__/lost.snap": "a"})
    commit(repo)
    changes = staged(
        repo,
        {
            "app/frontend/src/price.ts": PRICE.replace("a + 1", "a + 2"),
            "app/frontend/src/__snapshots__/price.test.ts.snap": "b",
            "app/frontend/__snapshots__/lost.snap": "b",
        },
    )
    said = test_first.structural(repo, changes, reach=NONE)
    assert [line.split(" changed")[0] for line in said] == [
        "app/frontend/__snapshots__/lost.snap: the snapshot",
        "app/frontend/src/__snapshots__/price.test.ts.snap: the snapshot",
    ]
    assert all("(app/frontend/src/price.ts)" in line for line in said)


# --- rule 1: red first ---


class Stand:
    """Stand-ins for the runners: what each case does on the base's code, and what was asked."""

    def __init__(self, passing=(), collected=(), fail=None):
        self.passing, self.collected, self.fail, self.asked = set(passing), set(collected), fail, []

    def pytest(self, cwd, nodes):
        self.asked.append(("pytest", cwd.name, nodes, sorted(p.name for p in (cwd / "tests").iterdir())))
        if self.fail == "pytest":
            raise test_first_run.RunError("pytest broke")
        out = {f"{n}[{k}]": f"{n}[{k}]" in self.passing for n in nodes for k in (1, 2)}
        return out | {n: n in self.passing for n in nodes}

    def collect(self, cwd, nodes):
        if self.fail == "collect":
            raise test_first_run.RunError("collect broke")
        return self.collected

    def vitest(self, cwd, file, name):
        self.asked.append(("vitest", cwd.name, file, name, (cwd / "node_modules").is_symlink()))
        return name in self.passing

    def jest(self, cwd, file, name):
        self.asked.append(("jest", cwd.name, file, name))
        return False

    def runners(self):
        return test_first_run.Runners(pytest=self.pytest, collect=self.collect, vitest=self.vitest, jest=self.jest)


def test_a_new_test_that_passes_on_the_code_before_is_named(repo):  # AC-1, AC-4
    base = git(repo, "rev-parse", "HEAD").strip()
    (repo / "app/frontend/node_modules").mkdir()
    files(
        repo,
        {
            "app/backend/tests/test_orders.py": TEST_ORDERS
            + "\n\ndef test_tax():\n    assert 1\n\n\ndef test_red():\n    assert 0\n",
            "app/frontend/src/price.test.ts": TEST_PRICE + 'it("still adds", () => expect(price(2)).toBe(3));\n',
            "app/frontend/src/cart.test.ts": 'it("is new", () => {});\n',
        },
    )
    commit(repo)
    stand = Stand(passing={"tests/test_orders.py::test_tax", "^still\\ adds$"})
    said = test_first.red_first(repo, base, stand.runners())
    assert said == [
        f"app/backend/tests/test_orders.py::test_tax passes on the code before the change ({base}): it tests nothing "
        "new. Make it fail without the change (red first), or drop it.",
        f"app/frontend/src/price.test.ts::still adds passes on the code before the change ({base}): it tests nothing "
        "new. Make it fail without the change (red first), or drop it.",
    ]
    assert stand.asked[0] == (
        "pytest",
        "backend",
        ["tests/test_orders.py::test_tax", "tests/test_orders.py::test_red"],
        ["test_orders.py"],
    )
    assert stand.asked[1:] == [
        ("vitest", "frontend", "src/cart.test.ts", "^is\\ new$", True),
        ("vitest", "frontend", "src/price.test.ts", "^still\\ adds$", True),
    ]
    assert git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1  # AC-5
    assert git(repo, "status", "--porcelain") == ""
    assert (repo / "app/frontend/node_modules").is_dir() and not (repo / "app/frontend/node_modules").is_symlink()


def test_new_parametrized_values_are_new_cases(repo):  # AC-1
    more = "import pytest\n\n\n@pytest.mark.parametrize('a', [1])\ndef test_a(a):\n    assert a\n"
    files(repo, {"app/backend/tests/test_more.py": more})
    base = commit(repo)
    files(repo, {"app/backend/tests/test_more.py": more.replace("[1]", "[1, 2]")})
    commit(repo)
    both = {"tests/test_more.py::test_a[1]", "tests/test_more.py::test_a[2]"}
    said = test_first.red_first(repo, base, Stand(passing=both, collected={"tests/test_more.py::test_a[1]"}).runners())
    assert [line.split(" passes")[0] for line in said] == ["app/backend/tests/test_more.py::test_a[2]"]
    broke = test_first.red_first(repo, base, Stand(fail="collect").runners())
    assert broke == [
        f"app/backend/tests/test_more.py: its new tests could not be run against the code before ({base}): collect broke"
    ]


def test_a_run_that_cannot_be_made_is_named_never_a_pass(repo):  # AC-1
    packages = {"app/web/package.json": json.dumps({"devDependencies": {"jest": "29"}}), "app/plain/package.json": "{}"}
    files(repo, packages | {"app/e2e/package.json": "{}"})
    base = commit(repo)
    files(
        repo,
        {
            "app/backend/tests/test_orders.py": TEST_ORDERS + "\n\ndef test_tax():\n    assert 1\n",
            "app/frontend/src/price.test.ts": TEST_PRICE + 'it("more", () => {});\n',
            "app/web/a.test.js": 'it("jests", () => {});\n',
            "app/plain/a.test.js": 'it("runs on nothing", () => {});\n',
            "app/e2e/flow.spec.ts": 'import { test } from "@playwright/test";\ntest("walks", () => {});\n',
        },
    )
    (repo / "app/web/node_modules").mkdir(parents=True)
    commit(repo)
    stand = Stand(fail="pytest")
    said = test_first.red_first(repo, base, stand.runners())
    why = f"its new tests could not be run against the code before ({base})"
    assert said == [
        f"app/backend/tests/test_orders.py: {why}: pytest broke",
        f"app/frontend/src/price.test.ts: {why}: no node_modules in app/frontend: install the frontend's packages (npm ci) first",
        f"app/plain/a.test.js: {why}: no vitest or jest in its package.json",
    ]
    assert ("jest", "web", "a.test.js", "^jests$") in stand.asked
    assert test_first.red_first(repo, "HEAD", stand.runners()) == []  # no change since


def test_no_worktree_of_the_base_is_said(repo, monkeypatch):
    base = git(repo, "rev-parse", "HEAD").strip()
    files(repo, {"app/backend/tests/test_orders.py": TEST_ORDERS + "\n\ndef test_tax():\n    assert 1\n"})
    commit(repo)

    @contextlib.contextmanager
    def broken(root, commit):
        raise test_first.trees.TreeError("no room")
        yield

    monkeypatch.setattr(test_first.trees, "worktree", broken)
    assert test_first.red_first(repo, base, Stand().runners()) == [
        f"the new tests could not be run against the code before ({base}): no room"
    ]


def test_a_real_pytest_run_against_the_base(repo):  # AC-1, AC-5
    base = git(repo, "rev-parse", "HEAD").strip()
    files(
        repo,
        {
            "app/backend/shop/orders.py": ORDERS + "\n\ndef fee():\n    return 5\n",
            "app/backend/tests/test_orders.py": TEST_ORDERS.replace("import total", "import fee, total")
            + "\n\ndef test_fee():\n    assert fee() == 5\n",
            "app/backend/tests/test_old.py": "from shop.orders import total\n\n\ndef test_still():\n    assert total(0) == 1\n",
        },
    )
    commit(repo)
    said = test_first.red_first(repo, base)
    assert said == [
        f"app/backend/tests/test_old.py::test_still passes on the code before the change ({base}): it tests nothing "
        "new. Make it fail without the change (red first), or drop it."
    ]  # test_fee fails there: fee is not in the code before
    assert git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1
    assert git(repo, "status", "--porcelain") == ""


def test_covered_at_base_asks_refactor_covered_in_the_worktree(repo, monkeypatch):
    seen = []

    def tests_for(tree, rel):
        seen.append((tree.name, (tree / rel).is_file()))
        if rel.endswith("cart.ts"):
            raise LookupError("no node")
        return [{"test": "x"}]

    monkeypatch.setattr(test_first.refactor_covered, "tests_for", tests_for)
    found = test_first.covered_at_base(repo, "HEAD", ["app/frontend/src/price.ts", "app/frontend/src/cart.ts"])
    assert found == {"app/frontend/src/price.ts"} and seen == [("base", True), ("base", True)]
    assert test_first.covered_at_base(repo, "nothing", ["app/frontend/src/price.ts"]) == set()
