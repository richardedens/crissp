"""E11-F10-06: the split tool proposes where a function or component divides by responsibility (a hook, a
sub-component, a pure helper, an API call), with each part's inputs, outputs and estimated score against the limits,
or says why it stays one. It writes nothing; its TypeScript side (frontend-lint/refactor/split.mjs) is stood in for
here and tested with the real compiler by split.test.mjs."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_node
import refactor_split
import refactor_tools

SCORE = {"complexity": 2, "cognitive": 1, "lines": 6}
SHOP = {
    "unit": {
        "name": "Shop",
        "kind": "component",
        "lines": [5, 40],
        "score": {"complexity": 14, "cognitive": 5, "lines": 160},
    },
    "groups": [
        {
            "kind": "hook",
            "name": "useOrders",
            "lines": [6, 17],
            "inputs": ["customer"],
            "outputs": ["orders", "loading"],
            "score": {"complexity": 1, "cognitive": 0, "lines": 13},
        },
        {
            "kind": "api",
            "name": "fetchOrders",
            "lines": [10, 11],
            "inputs": ["customer"],
            "outputs": ["response"],
            "score": SCORE,
        },
        {
            "kind": "helper",
            "name": "computeTotal",
            "lines": [[19, 20], [22, 22]],
            "inputs": [],
            "outputs": ["total"],
            "score": {"complexity": 12, "cognitive": 11, "lines": 60},
        },
        {
            "kind": "component",
            "name": "OrderItem",
            "lines": [30, 30],
            "inputs": ["order"],
            "outputs": ["<li>"],
            "score": SCORE,
        },
    ],
    "rest": {"score": {"complexity": 2, "cognitive": 1, "lines": 17}},
    "one": None,
}
SETTLE = {
    "unit": {
        "name": "settle",
        "kind": "function",
        "lines": [1, 14],
        "score": {"complexity": 5, "cognitive": 6, "lines": 14},
    },
    "groups": [],
    "rest": {"score": {"complexity": 5, "cognitive": 6, "lines": 14}},
    "one": "its statements all share balance, carried: one responsibility",
}


class Node:
    """A stand-in for node running split.mjs: what it was asked, and what it answers."""

    def __init__(self, answer: dict):
        self.stdout = json.dumps(answer)
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        return subprocess.CompletedProcess(argv, 0, self.stdout, "")


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    for name in ("Shop.tsx", "settle.ts", "view.py"):
        (tmp_path / "src" / name).write_text("// a stand-in\n")
    return tmp_path


def _tools(node: Node, root: Path) -> refactor_node.Tools:
    env = {"CRISSP_CACHE": str(root / "cache"), "HOME": str(root)}
    return refactor_node.Tools(
        which={"npm": "/bin/npm", "node": "/bin/node"}.get, install=lambda a, c: 0, run=node, env=env
    )


def test_the_proposal_is_the_scripts_answer_to_the_file_and_the_name(project):
    """covers: E11-F10-06/AC-1, AC-2, AC-3 (proposal: the groups with kind, inputs, outputs and score, as split.mjs
    gives them)"""
    node = Node(SHOP)
    assert refactor_split.proposal(project, "src/Shop.tsx", "Shop", _tools(node, project)) == SHOP
    ((argv, kw),) = node.calls
    assert argv[-1] == str(refactor_node.SCRIPTS / "split.mjs")
    assert json.loads(kw["input"]) == {"file": "src/Shop.tsx", "name": "Shop"}
    assert kw["cwd"] == project


def test_the_answer_names_each_part_its_inputs_outputs_and_score_against_the_limits(project):
    """covers: E11-F10-06/AC-1, AC-2, AC-3 (each part's kind, inputs, outputs and score against the limits, and the
    remainder's); AC-5 only as the answer's words: split.test.mjs proves it with the real split.mjs"""
    said = refactor_split.answer(
        project, "split", {"file": "src/Shop.tsx", "name": "Shop"}, _tools(Node(SHOP), project)
    )
    assert said.splitlines()[:6] == [
        "split Shop (component, src/Shop.tsx 5-40): complexity 14 (over 10), cognitive 5, lines 160 (over 150);"
        " it divides by responsibility into 4:",
        "- hook useOrders (6-17): in customer; out orders, loading; complexity 1, cognitive 0, lines 13",
        "- api fetchOrders (10-11): in customer; out response; complexity 2, cognitive 1, lines 6",
        "- helper computeTotal (19-20, 22): in nothing; out total; complexity 12 (over 10), cognitive 11 (over 10),"
        " lines 60 (over 50)",
        "- component OrderItem (30): props order; renders <li>; complexity 2, cognitive 1, lines 6",
        "left in Shop: complexity 2, cognitive 1, lines 17",
    ]
    assert (
        "a custom hook owns" in said and "the API layer" in said and "pure function" in said and "sub-component" in said
    )
    assert "Nothing was written" in said
    assert len(said) < 2000


def test_a_tangle_is_said_to_stay_one_with_why(project):
    """covers: E11-F10-06/AC-4"""
    said = refactor_split.answer(
        project, "split", {"file": "src/settle.ts", "name": "settle"}, _tools(Node(SETTLE), project)
    )
    assert said.splitlines()[0] == (
        "split settle (function, src/settle.ts 1-14): complexity 5, cognitive 6, lines 14; it stays one:"
        " its statements all share balance, carried: one responsibility"
    )
    assert "- " not in said and "left in" not in said


def test_the_project_may_hold_stricter_limits_and_crissps_hold_without_them(project):
    """covers: E11-F10-06/AC-3 (the limits a score is held to: crissp's, or the project's stricter ones)"""
    assert refactor_split.held(project) == {"ccn": 10, "cognitive": 10, "nloc": 50, "component_lines": 150}
    (project / "crissp" / "testsuite").mkdir(parents=True)
    (project / "crissp" / "testsuite" / "suites.json").write_text(json.dumps({"complexity": {"limits": {"ccn": 8}}}))
    assert refactor_split.held(project)["ccn"] == 8
    said = refactor_split.answer(
        project, "split", {"file": "src/settle.ts", "name": "settle"}, _tools(Node(SETTLE), project)
    )
    assert "complexity 5, " in said


@pytest.mark.parametrize(
    ("args", "said"),
    [
        ({"file": "src/view.py", "name": "View"}, r"Python comes with E11-F10-10"),
        (
            {"file": "src/notes.md", "name": "View"},
            r"split reads \.ts, \.tsx, \.js, \.jsx, \.mjs, \.cjs: not src/notes\.md",
        ),
        ({"file": "../elsewhere.ts", "name": "View"}, r"\.\./elsewhere\.ts is not in the project"),
        ({"file": "src/Shop.tsx"}, r"split needs file and name"),
        ({"file": "src/Shop.tsx", "name": ""}, r"split needs file and name"),
        ({"file": 3, "name": "Shop"}, r"split needs file and name"),
    ],
)
def test_a_wrong_question_is_a_value_error(project, args, said):
    with pytest.raises(ValueError, match=said):
        refactor_split.answer(project, "split", args, _tools(Node(SHOP), project))


def test_a_missing_file_is_said(project):
    with pytest.raises(LookupError, match=r"no file src/Cart\.tsx in the project"):
        refactor_split.answer(project, "split", {"file": "src/Cart.tsx", "name": "Cart"}, _tools(Node(SHOP), project))


def test_the_tool_is_offered_by_the_registry_and_says_when_to_call_it():
    loaded = refactor_tools.loaded()
    assert "split" in loaded
    (tool,) = refactor_split.TOOLS
    assert tool["name"] == "split" and tool in refactor_tools.tools(loaded)
    assert tool["description"].startswith("When a function or component is over the limits")
    schema = tool["inputSchema"]
    assert schema["additionalProperties"] is False and schema["required"] == ["file", "name"]
