"""E11-F10-08: check_refactor: one refactor step proven in seconds. For the changed files (or those named): the tests
that cover them (the covered tool's tests_for) run with the project's runner, their lint and their score against HEAD
(score.mjs), what went up, what is still over, and a split that only games the counter (the hook's judgement,
lib/touch.py and lib/gaming.py). It writes nothing. Here a stand-in node, covered module and test runner answer."""

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest
from test_refactor_score import Node, _git, _unit, tools

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_check


class Runner:
    """A stand-in for vitest or jest: what it was run with, and the JSON report it writes (None: none)."""

    def __init__(self, report: dict | None = None, timeout: bool = False):
        self.report, self.timeout, self.calls = report, timeout, []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        if self.timeout:
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        out = next(a.split("=", 1)[1] for a in argv if a.startswith("--outputFile="))
        if self.report is not None:
            Path(out).write_text(json.dumps(self.report))
        return subprocess.CompletedProcess(argv, 1, "some output", "it broke")


def covered(found: dict) -> types.SimpleNamespace:
    """A stand-in covered module: per file, the tests that reach it."""
    return types.SimpleNamespace(tests_for=lambda root, file, name=None: found.get(file, []))


PASSED = {"numTotalTests": 3, "numFailedTests": 0, "testResults": []}


def _report(*results: dict) -> dict:
    return {"numTotalTests": 4, "numFailedTests": 1, "testResults": list(results)}


@pytest.fixture
def repo(tmp_path):
    """A web project: Orders.tsx committed and changed, New.ts untracked, a Python file and notes changed too."""
    root = tmp_path / "project"
    (root / "web" / "src").mkdir(parents=True)
    _git(root, "init", "-q")
    for name in ("web/src/Orders.tsx", "web/src/Gone.ts", "app.py", "notes.md"):
        (root / name).write_text("// start\n")
    (root / "web" / "package.json").write_text(json.dumps({"devDependencies": {"vitest": "3.0.0"}}))
    _git(root, "add", ".")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")
    for name in ("web/src/Orders.tsx", "web/src/New.ts", "app.py", "notes.md"):
        (root / name).write_text("// now\n")
    (root / "web" / "src" / "Gone.ts").unlink()
    return root


def _bin(folder: Path, name: str) -> None:
    (folder / "node_modules" / ".bin").mkdir(parents=True, exist_ok=True)
    (folder / "node_modules" / ".bin" / name).write_text("")


def check(root, node, **given):
    """check_refactor with stand-ins: given files (default: the changed ones), run (a Runner) and found (what the
    covered module answers per file; default: no covered module)."""
    found = given.get("found")
    module = None if found is None else covered(found)
    deps = refactor_check.Deps(tools(node, root.parent), given.get("run") or Runner(PASSED), lambda: module)
    args = {"files": given["files"]} if "files" in given else {}
    return refactor_check.answer(root, "check_refactor", args, deps)


NOW = {"web/src/Orders.tsx": [_unit("Orders", kind="component")], "web/src/New.ts": [_unit("a")]}


def test_the_changed_scripts_are_checked_and_the_rest_left_out(repo):
    """covers: E11-F10-08/AC-2"""
    node = Node(NOW, {"web/src/Orders.tsx": [_unit("Orders", kind="component")]})
    said = check(repo, node)
    assert [f["file"] for f in node.requests[0]["files"]] == ["web/src/New.ts", "web/src/Orders.tsx"]
    assert node.requests[0]["function"] is None
    lines = said.splitlines()
    assert lines[0] == "check_refactor: 2 files against HEAD (Python comes with E11-F10-10: app.py left out)"
    assert "web/src/New.ts: nothing went up, nothing over, the lint is clean" in lines
    assert lines[-1].startswith("not done: the tests did not run")


def test_what_went_up_what_is_over_and_a_gamed_split(repo):
    """covers: E11-F10-08/AC-2, AC-3"""
    node = Node(
        {
            "web/src/Orders.tsx": [
                _unit("Orders", kind="component", ccn=12, nloc=40),
                _unit("part2", 30),
                _unit("Total", 50, ccn=11),
            ]
        },
        {"web/src/Orders.tsx": [_unit("Orders", kind="component", ccn=9, nloc=60)]},
    )
    said = check(repo, node, files=["web/src/Orders.tsx"])
    assert said.splitlines()[:6] == [
        "check_refactor: 1 files against HEAD",
        "web/src/Orders.tsx",
        "  went up: Orders complexity 9 → 12",
        "  over: Orders complexity 12 > 10; Total complexity 11 > 10 (new)",
        "  gamed: web/src/Orders.tsx::part2 is new and its name says nothing: name it for what it does or gives back.",
        "tests: not run: the covered tool is not in this crissp yet (E11-F10-03), so the tests that cover these files "
        "are not known",
    ]
    assert said.splitlines()[-1] == "not done: 1 went up, 2 over, 1 gamed, the tests did not run"


def test_the_lint_findings_are_named(repo):
    """covers: E11-F10-08/AC-2"""
    node = Node(NOW)
    node._file = lambda asked, name: {
        "file": asked["file"],
        "now": [],
        "head": None,
        "findings": [{"line": 3, "column": 5, "rule": "no-nested-ternary", "message": "Do not nest ternaries."}],
    }
    said = check(repo, node, files=["web/src/New.ts"])
    assert "  lint: 3:5 no-nested-ternary: Do not nest ternaries." in said.splitlines()
    assert said.splitlines()[-1] == "not done: 1 lint finding, the tests did not run"


def test_the_covering_tests_run_with_the_projects_runner_and_their_failures_are_named(repo):
    """covers: E11-F10-08/AC-1"""
    _bin(repo / "web", "vitest")
    found = {
        "web/src/Orders.tsx": [
            {"test": "web/src/Orders.test.tsx", "kind": "import", "via": ["web/src/Orders.tsx"]},
            {"test": "uxsuite/journeys/orders.json", "kind": "journey", "via": []},
        ],
        "web/src/New.ts": [{"test": "web/src/Orders.test.tsx", "kind": "import", "via": []}],
    }
    failed = {
        "name": str(repo / "web" / "src" / "Orders.test.tsx"),
        "status": "failed",
        "assertionResults": [
            {"fullName": "Orders adds", "status": "failed", "failureMessages": ["expected 1 to be 2\n  at x"]},
            {"fullName": "Orders lists", "status": "passed", "failureMessages": []},
        ],
    }
    broken = {"name": str(repo / "web" / "src" / "Broken.test.ts"), "status": "failed", "message": "SyntaxError: x\n"}
    run = Runner(_report(failed, broken))
    said = check(repo, Node(NOW), run=run, found=found)
    ((argv, kw),) = run.calls
    assert argv[0] == str(repo / "web" / "node_modules" / ".bin" / "vitest")
    assert argv[1:3] == ["run", "--reporter=json"] and argv[-1] == "src/Orders.test.tsx"
    assert kw["cwd"] == repo / "web" and kw["timeout"] == refactor_check.TIMEOUT and kw["env"]["CI"] == "1"
    assert not Path(argv[3].split("=", 1)[1]).exists()  # the report was written outside the project, and is gone
    assert said.splitlines()[-6:] == [
        "tests (vitest in web): 1 files, 4 tests, 1 failed",
        "  - web/src/Orders.test.tsx > Orders adds: expected 1 to be 2",
        "  - web/src/Broken.test.ts: SyntaxError: x",
        "  not run here: uxsuite/journeys/orders.json (journey: crissp ux)",
        "",
        "not done: 2 test failures",
    ]


def test_jest_from_the_dependencies_and_a_run_that_passes(repo):
    """covers: E11-F10-08/AC-1"""
    (repo / "web" / "package.json").write_text(json.dumps({"dependencies": {"jest": "29.0.0"}}))
    _bin(repo, "jest")  # hoisted: the project's own node_modules
    found = {"web/src/New.ts": [{"test": "web/src/New.test.ts", "kind": "import", "via": []}]}
    run = Runner(PASSED)
    said = check(repo, Node(NOW), files=["web/src/New.ts"], run=run, found=found)
    ((argv, _),) = run.calls
    assert argv[0] == str(repo / "node_modules" / ".bin" / "jest")
    assert argv[1:] == ["--json", argv[2], "--runTestsByPath", "src/New.test.ts"]
    assert said.splitlines()[-3:] == [
        "tests (jest in web): 1 files, 3 tests, 0 failed",
        "",
        "done: nothing went up, nothing over, nothing gamed, the lint is clean, the covering tests pass",
    ]


@pytest.mark.parametrize(
    ("setup", "run", "said"),
    [
        ("no runner", Runner(PASSED), "  web/src/New.test.ts: no vitest or jest in a package.json above it"),
        ("no binary", Runner(PASSED), "  vitest is not installed (node_modules/.bin/vitest): npm install in web"),
        ("binary", Runner(timeout=True), f"  vitest took over {refactor_check.TIMEOUT} s"),
        ("binary", Runner(None), "  vitest wrote no report (exit 1): some output it broke"),
    ],
)
def test_tests_that_cannot_run_say_why(repo, setup, run, said):
    """covers: E11-F10-08/AC-1"""
    if setup == "no runner":
        (repo / "web" / "package.json").write_text("{}")
    if setup == "binary":
        _bin(repo / "web", "vitest")
    found = {"web/src/New.ts": [{"test": "web/src/New.test.ts", "kind": "import", "via": []}]}
    answer = check(repo, Node(NOW), files=["web/src/New.ts"], run=run, found=found)
    assert said in answer.splitlines()
    assert answer.splitlines()[-1] == "not done: the tests did not run"


def test_no_test_covers_them(repo):
    """covers: E11-F10-08/AC-1"""
    said = check(repo, Node(NOW), files=["web/src/New.ts"], found={})
    assert "tests: none cover these files: pin them first (the pin tool)" in said.splitlines()
    assert said.splitlines()[-1] == "not done: no test covers them"


def test_a_wrong_file_is_a_wrong_question(repo):
    """covers: E11-F10-08 (no criterion: the question is checked)"""
    with pytest.raises(ValueError, match="Python comes with E11-F10-10"):
        check(repo, Node(NOW), files=["app.py"])
    with pytest.raises(ValueError, match="files must be a list of paths"):
        check(repo, Node(NOW), files="web/src/New.ts")


def test_nothing_changed(repo):
    """covers: E11-F10-08/AC-2"""
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "now")
    assert check(repo, Node({})) == "check_refactor: no TypeScript or JavaScript file changed since HEAD"


def test_before_the_first_commit_every_file_is_new(tmp_path):
    """covers: E11-F10-08/AC-2"""
    _git(tmp_path, "init", "-q")
    (tmp_path / "a.ts").write_text("x\n")
    _git(tmp_path, "add", "a.ts")
    (tmp_path / "b.js").write_text("x\n")
    assert refactor_check.changed(tmp_path) == ["a.ts", "b.js"]


def test_outside_git_the_files_must_be_named(tmp_path):
    """covers: E11-F10-08/AC-2"""
    with pytest.raises(LookupError, match="needs a git repository"):
        refactor_check.changed(tmp_path)


def test_it_writes_nothing(repo):
    """covers: E11-F10-08/AC-4"""
    _bin(repo / "web", "vitest")
    before = subprocess.run(
        ["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True, check=False
    ).stdout
    found = {"web/src/New.ts": [{"test": "web/src/New.test.ts", "kind": "import", "via": []}]}
    check(repo, Node(NOW), run=Runner(PASSED), found=found)
    after = subprocess.run(
        ["git", "status", "--porcelain"], cwd=repo, capture_output=True, text=True, check=False
    ).stdout
    assert after == before


def test_the_real_covered_is_the_registrys(monkeypatch):
    """covers: E11-F10-08/AC-1"""
    monkeypatch.setattr(refactor_check.refactor_tools, "loaded", lambda: {"covered": "the module"})
    assert refactor_check.REAL.covered() == "the module"


def test_the_tool_says_when_to_call_it():
    """covers: E11-F10-08 (no criterion: the Why, an agent calls it after each step)"""
    (tool,) = refactor_check.TOOLS
    assert tool["name"] == "check_refactor"
    assert "after each step of a refactor" in tool["description"]
    assert tool["inputSchema"]["additionalProperties"] is False
