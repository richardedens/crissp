"""E11-F10-05: pin proposes a characterization test of one function, component or hook from how its real callers use
it (the uses tool's facts), and writes nothing. Its TypeScript side (frontend-lint/refactor/pin.mjs) is tested with the
real compiler in tests/pin.test.mjs; here node stands in, as in test_refactor_node.py."""

import json
import subprocess
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_node
import refactor_pin
import refactor_tools

PROPOSAL = {
    "path": "src/SaveBar.test.tsx",
    "code": 'import { render } from "@testing-library/react";\n',
    "check": ["as src/Page.tsx:9 calls it", "fill in title (src/Page.tsx:9 passes page.title)"],
}
FACTS = {
    "uses": [{"file": "src/Page.tsx", "line": 9, "via": "jsx", "passes": {"label": '"Save"'}}],
    "unpassed": [],
    "imports": [],
    "hooks": [],
    "api": [],
}


class Node:
    """A stand-in for node: the requests it was given, and its answer."""

    def __init__(self, answer):
        self.stdout = json.dumps(answer)
        self.requests = []

    def __call__(self, argv, **kw):
        self.requests.append(json.loads(kw["input"]))
        return subprocess.CompletedProcess(argv, 0, self.stdout, "")


class Uses:
    """A stand-in for the uses tool's module: facts(root, file, name), as refactor_uses offers it."""

    def __init__(self, facts):
        self.facts_given, self.asked = facts, []

    def facts(self, root, file, name):
        self.asked.append((root, file, name))
        return self.facts_given


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    for name in ("SaveBar.tsx", "total.py", "look.css"):
        (tmp_path / "src" / name).write_text("// a stand-in\n")
    return tmp_path


def _deps(tmp_path, node, uses=None):
    env = {"CRISSP_CACHE": str(tmp_path / "cache"), "HOME": str(tmp_path)}
    found = {"npm": "/bin/npm", "node": "/bin/node"}
    tools = refactor_node.Tools(which=found.get, install=lambda argv, cwd: 0, run=node, env=env)
    return refactor_pin.Deps(tools=tools, uses=lambda: uses)


def test_the_proposal_is_the_tests_path_its_code_and_what_to_check(project):
    """covers: E11-F10-05/AC-3, AC-4, AC-5 (the test's path named, what to check listed, nothing written: here node is
    a stand-in, so AC-5 is proven by pin.test.mjs with the real pin.mjs)"""
    node, uses = Node(PROPOSAL), Uses(FACTS)
    said = refactor_pin.answer(
        project, "pin", {"file": "src/SaveBar.tsx", "name": "SaveBar"}, _deps(project, node, uses)
    )
    assert node.requests == [{"file": "src/SaveBar.tsx", "name": "SaveBar", "uses": FACTS["uses"]}]
    assert uses.asked == [(project, "src/SaveBar.tsx", "SaveBar")]
    assert said.startswith("pin SaveBar: write this test at src/SaveBar.test.tsx")
    assert "see it green before you change SaveBar" in said and "pin writes nothing" in said
    assert '```tsx\nimport { render } from "@testing-library/react";\n```' in said
    assert said.endswith("Check:\n- as src/Page.tsx:9 calls it\n- fill in title (src/Page.tsx:9 passes page.title)")
    assert not (project / "src" / "SaveBar.test.tsx").exists()


def test_without_the_uses_tool_it_proposes_from_the_declaration(project):
    """covers: E11-F10-05/AC-4 (without the uses tool: no callers are asked for, none invented)"""
    node = Node(PROPOSAL | {"path": "lib/slug.test.mjs"})
    said = refactor_pin.answer(project, "pin", {"file": "src/SaveBar.tsx", "name": "SaveBar"}, _deps(project, node))
    assert node.requests[0]["uses"] is None
    assert "```js\n" in said


def test_a_long_list_of_what_to_check_is_cut_to_the_budget(project):
    """covers: E11-F10-05/AC-4 (a long list of what was not inferred is cut, and says there is more)"""
    many = PROPOSAL | {
        "code": "x" * 2000,
        "check": [f"fill in value{i} (src/Page.tsx:{i} passes v{i})" for i in range(40)],
    }
    said = refactor_pin.answer(
        project, "pin", {"file": "src/SaveBar.tsx", "name": "SaveBar"}, _deps(project, Node(many))
    )
    prose = said.replace("x" * 2000, "")
    assert len(prose) <= refactor_pin.BUDGET + 60
    assert prose.rstrip().endswith("more to check: run it and read what fails")
    assert "- fill in value0 " in prose


@pytest.mark.parametrize(
    ("args", "said"),
    [
        ({"file": "src/total.py", "name": "total"}, r"Python comes with E11-F10-10"),
        ({"file": "src/look.css", "name": "look"}, r"\.ts, \.tsx, \.js, \.jsx, \.mjs or \.cjs"),
        ({"file": "../elsewhere.tsx", "name": "X"}, r"inside the project"),
        ({"file": "src/SaveBar.tsx"}, r"pin needs file and name"),
        ({"file": "", "name": "X"}, r"pin needs file and name"),
        ({"file": 3, "name": "X"}, r"pin needs file and name"),
    ],
)
def test_a_wrong_question_is_refused(project, args, said):
    with pytest.raises(ValueError, match=said):
        refactor_pin.answer(project, "pin", args, _deps(project, Node(PROPOSAL)))


def test_another_tool_is_not_pins(project):
    with pytest.raises(ValueError, match="pin answers pin, not split"):
        refactor_pin.answer(project, "split", {}, _deps(project, Node(PROPOSAL)))


def test_what_is_missing_is_said(project):
    with pytest.raises(LookupError, match=r"no file src/Gone\.tsx"):
        refactor_pin.answer(project, "pin", {"file": "src/Gone.tsx", "name": "Gone"}, _deps(project, Node(PROPOSAL)))
    with pytest.raises(LookupError, match=r"pin\.mjs answered no proposal"):
        refactor_pin.answer(
            project, "pin", {"file": "src/SaveBar.tsx", "name": "X"}, _deps(project, Node({"path": "a"}))
        )


def test_the_uses_tool_is_found_through_the_registry(monkeypatch):
    found = types.SimpleNamespace(facts=None)
    monkeypatch.setattr(refactor_tools, "loaded", lambda: {"uses": found})
    assert refactor_pin.Deps().uses() is found
    monkeypatch.setattr(refactor_tools, "loaded", dict)
    assert refactor_pin.Deps().uses() is None


def test_the_tool_says_when_to_call_it_and_takes_a_file_and_a_name():
    (tool,) = refactor_pin.TOOLS
    assert tool["name"] == "pin"
    assert "when covered says no test reaches the code" in tool["description"]
    schema = tool["inputSchema"]
    assert schema["additionalProperties"] is False and schema["required"] == ["file", "name"]
    assert set(schema["properties"]) == {"file", "name"}


def test_the_registry_offers_pin():
    assert "pin" in refactor_tools.loaded()
    assert [t["name"] for t in refactor_tools.loaded()["pin"].TOOLS] == ["pin"]
