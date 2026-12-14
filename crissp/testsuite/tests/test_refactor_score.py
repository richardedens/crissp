"""E11-F10-02: score: one function's (or every one's in a file, worst first) complexity, cognitive complexity, lines,
nesting, parameters, JSX depth and statements, each against crissp's limit, now and at HEAD. The numbers come from
frontend-lint/refactor/score.mjs (the kit's ESLint, tested by its own node tests); here a stand-in node answers."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import limits
import refactor_node
import refactor_score

LOW = {"ccn": 1, "cognitive": 0, "nloc": 3, "nesting": 0, "params": 1, "jsx_depth": 0, "statements": 1}


def _unit(name, line=1, kind="function", **measures):
    return {"name": name, "kind": kind, "line": line, "end": line + 9, "measures": LOW | measures}


class Node:
    """A stand-in for node running score.mjs: the requests it got, and per file what it answers now and at HEAD."""

    def __init__(self, now: dict, head: dict | None = None, error: str | None = None):
        self.now, self.head, self.error, self.requests = now, head or {}, error, []

    def __call__(self, argv, **kw):
        request = json.loads(kw["input"])
        self.requests.append(request)
        if self.error:
            return subprocess.CompletedProcess(argv, 0, json.dumps({"error": self.error}), "")
        answer = {"files": [self._file(f, request.get("function")) for f in request["files"]]}
        return subprocess.CompletedProcess(argv, 0, json.dumps(answer), "")

    def _file(self, asked, name):
        pick = (lambda units: [u for u in units if u["name"] == name]) if name else list
        head = None if asked["head"] is None else pick(self.head.get(asked["file"], []))
        return {"file": asked["file"], "now": pick(self.now[asked["file"]]), "head": head, "findings": []}


def tools(node: Node, tmp_path: Path) -> refactor_node.Tools:
    found = {"npm": "/bin/npm", "node": "/bin/node"}
    return refactor_node.Tools(which=found.get, install=lambda argv, cwd: 0, run=node, env={"HOME": str(tmp_path)})


def _git(root: Path, *argv: str) -> None:
    subprocess.run(["git", *argv], cwd=root, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "project"
    (root / "web").mkdir(parents=True)
    _git(root, "init", "-q")
    (root / "web" / "Orders.tsx").write_text("export function Orders() {}\n")
    _git(root, "add", ".")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "start")
    (root / "web" / "Orders.tsx").write_text("export function Orders() { return 1; }\n")
    return root


def ask(root: Path, node: Node, **args) -> str:
    return refactor_score.answer(root, "score", args, tools(node, root.parent))


def test_one_function_against_its_limits_now_and_at_head(repo):
    """covers: E11-F10-02/AC-1, AC-2"""
    node = Node(
        {"web/Orders.tsx": [_unit("Orders", 3, "component", ccn=12, nloc=120), _unit("total")]},
        {"web/Orders.tsx": [_unit("Orders", 3, "component", ccn=9, nloc=130)]},
    )
    said = ask(repo, node, file="web/Orders.tsx", function="Orders")
    assert node.requests == [
        {"files": [{"file": "web/Orders.tsx", "head": "export function Orders() {}\n"}], "function": "Orders"}
    ]
    lines = said.splitlines()
    assert lines[0] == "Orders (component, web/Orders.tsx:3-12): over the limits on complexity"
    assert lines[1].split() == ["complexity", "12", "HEAD", "9", "limit", "10", "over,", "up", "3"]
    assert lines[3].split() == ["lines", "120", "HEAD", "130", "limit", "150", "down", "10"]  # a component's lines
    assert lines[4].split() == ["nesting", "0", "HEAD", "0", "limit", "3"]
    assert len(said) < 1500


def test_a_new_function_and_a_new_file_have_no_head_side(repo):
    """covers: E11-F10-02/AC-2"""
    node = Node({"web/Orders.tsx": [_unit("Orders")]}, {"web/Orders.tsx": []})
    said = ask(repo, node, file="web/Orders.tsx", function="Orders")
    assert said.splitlines()[0] == "Orders (function, web/Orders.tsx:1-10): within the limits; new since HEAD"
    assert said.splitlines()[1].split() == ["complexity", "1", "new", "limit", "10"]
    (repo / "web" / "New.ts").write_text("export const a = () => 1;\n")
    node = Node({"web/New.ts": [_unit("a")]})
    said = ask(repo, node, file=str(repo / "web" / "New.ts"), function="a")
    assert node.requests[0]["files"][0] == {"file": "web/New.ts", "head": None}
    assert said.splitlines()[0] == "a (function, web/New.ts:1-10): within the limits; a new file, no HEAD side"
    assert ask(repo, node, file="web/New.ts").splitlines() == [
        "score web/New.ts: 1 functions, 0 over the limits; a new file, no HEAD side, worst first (name one for all its "
        "measures)",
        "- a (function, 1-10): within the limits",
    ]


def test_every_function_in_a_file_worst_first(repo):
    """covers: E11-F10-02/AC-1"""
    node = Node(
        {
            "web/Orders.tsx": [
                _unit("fine"),
                _unit("knot", 20, ccn=14, cognitive=12),
                _unit("long", 40, nloc=60),
                _unit("cjs", 60, cognitive=None, jsx_depth=None),
            ]
        },
        {"web/Orders.tsx": [_unit("knot", 20, ccn=11, cognitive=12), _unit("long", 40, nloc=60)]},
    )
    said = ask(repo, node, file="web/Orders.tsx")
    assert node.requests[0]["function"] is None
    assert said.splitlines() == [
        "score web/Orders.tsx: 4 functions, 2 over the limits, worst first (name one for all its measures)",
        "- knot (function, 20-29): over: complexity 14 > 10 (HEAD 11), cognitive 12 > 10 (HEAD 12)",
        "- long (function, 40-49): over: lines 60 > 50 (HEAD 60)",
        "- fine (function, 1-10): within the limits; new since HEAD",
        "- cjs (function, 60-69): within the limits; new since HEAD",
    ]


def test_an_unmeasured_value_is_said_as_such(repo):
    """covers: E11-F10-02/AC-1"""
    node = Node({"web/Orders.tsx": [_unit("cjs", cognitive=None)]})
    said = ask(repo, node, file="web/Orders.tsx", function="cjs")
    assert "cognitive        -  not measured here" in said


def test_a_file_without_functions(repo):
    """covers: E11-F10-02/AC-1"""
    said = ask(repo, Node({"web/Orders.tsx": []}), file="web/Orders.tsx")
    assert said == "score web/Orders.tsx: no functions, components or hooks"


@pytest.mark.parametrize(
    ("file", "said"),
    [
        ("app/models.py", r"Python comes with E11-F10-10"),
        ("web/style.css", r"score answers for \.ts, \.tsx, \.js, \.jsx, \.mjs, \.cjs"),
        ("web/Gone.tsx", r"no file web/Gone\.tsx"),
        ("../outside.ts", r"outside the project"),
        ("", r"score needs a file"),
        (3, r"score needs a file"),
    ],
)
def test_a_wrong_file_is_a_wrong_question(repo, file, said):
    """covers: E11-F10-02 (no criterion: the question is checked)"""
    (repo / "web" / "style.css").write_text("a {}\n")
    with pytest.raises(ValueError, match=said):
        ask(repo, Node({}), file=file)


def test_a_function_that_is_not_there_is_refused_by_the_script(repo):
    """covers: E11-F10-02/AC-3"""
    node = Node({}, error="No function, component or hook Gone in web/Orders.tsx; there are: Orders")
    with pytest.raises(ValueError, match="there are: Orders"):
        ask(repo, node, file="web/Orders.tsx", function="Gone")
    with pytest.raises(ValueError, match="function must be a name"):
        ask(repo, node, file="web/Orders.tsx", function=4)


def test_outside_git_there_is_no_head_side(tmp_path):
    """covers: E11-F10-02/AC-2"""
    (tmp_path / "a.ts").write_text("export const a = 1;\n")
    assert refactor_score.head_text(tmp_path, "a.ts") is None


def test_the_project_limits_hold(repo, monkeypatch):
    """covers: E11-F10-02/AC-1"""
    monkeypatch.setattr(refactor_score.baseline_limits, "held", lambda root: {**_held(), "ccn": 8})
    node = Node({"web/Orders.tsx": [_unit("Orders", ccn=9)]})
    assert "over: complexity 9 > 8" in ask(repo, node, file="web/Orders.tsx")


def _held():
    return {name: limit.hard for name, limit in limits.CRISSP.items()}


def test_the_tool_says_when_to_call_it():
    """covers: E11-F10-02 (no criterion: the Why, an agent calls it after every edit)"""
    (tool,) = refactor_score.TOOLS
    assert tool["name"] == "score"
    assert "after every edit of a function over the limits" in tool["description"]
    assert tool["inputSchema"]["additionalProperties"] is False
    assert tool["inputSchema"]["required"] == ["file"]
