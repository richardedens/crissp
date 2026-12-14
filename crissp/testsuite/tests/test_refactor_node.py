"""E11-F10-01: a refactor tool's TypeScript side runs through lib/refactor_node.py: frontend-lint/refactor/<script>.mjs
with the kit's pinned TypeScript (installed into crissp's cache, as the frontend lint is), a JSON request in and a JSON
answer out. Nothing it runs speaks on stdout (the crissp tool's MCP channel), and what is missing is said."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import frontend_lint
import refactor_node


class Node:
    """A stand-in for node: what it was asked, and what it answers."""

    def __init__(self, stdout="{}", returncode=0, stderr="", timeout=False):
        self.stdout, self.returncode, self.stderr, self.timeout = stdout, returncode, stderr, timeout
        self.calls = []

    def __call__(self, argv, **kw):
        self.calls.append((argv, kw))
        if self.timeout:
            raise subprocess.TimeoutExpired(argv, kw["timeout"])
        return subprocess.CompletedProcess(argv, self.returncode, self.stdout, self.stderr)


def _tools(runs: Node, env: dict, installs: int = 0, **missing: None) -> refactor_node.Tools:
    """What node runs and answers, npm ci's exit code, and node and npm found (missing: the ones that are not)."""
    found = {"npm": "/bin/npm", "node": "/bin/node"} | missing
    return refactor_node.Tools(which=found.get, install=lambda argv, cwd: installs, run=runs, env=env)


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(refactor_node, "SCRIPTS", tmp_path / "scripts")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "units.mjs").write_text("// a stand-in")
    return {"CRISSP_CACHE": str(tmp_path / "cache"), "HOME": str(tmp_path)}


def test_the_script_gets_the_request_and_the_kit_and_its_answer_comes_back(tmp_path, env):
    """covers: E11-F10-01/AC-2"""
    node = Node(stdout=json.dumps({"units": [{"name": "Page"}]}))
    answer = refactor_node.ask(tmp_path, "units", {"file": "a.tsx"}, _tools(node, env))
    assert answer == {"units": [{"name": "Page"}]}
    ((argv, kw),) = node.calls
    assert argv == ["/bin/node", str(refactor_node.SCRIPTS / "units.mjs")]
    assert json.loads(kw["input"]) == {"file": "a.tsx"}
    assert kw["cwd"] == tmp_path and kw["capture_output"] and kw["timeout"] == refactor_node.TIMEOUT
    assert kw["env"]["CRISSP_KIT"] == str(frontend_lint.place(env))
    assert (frontend_lint.place(env) / frontend_lint.DONE).exists()  # installed first, once


def test_a_refusal_of_the_script_is_a_wrong_question(tmp_path, env):
    """covers: E11-F10-01/AC-2"""
    node = Node(stdout=json.dumps({"error": "No function Page in a.tsx; there are: App"}))
    with pytest.raises(ValueError, match=r"No function Page in a\.tsx; there are: App"):
        refactor_node.ask(tmp_path, "units", {}, _tools(node, env))


@pytest.mark.parametrize(
    ("node", "said"),
    [
        (Node(returncode=1, stderr="line 1\nTypeError: boom\n"), "units.mjs failed: line 1 TypeError: boom"),
        (Node(stdout="not json"), "units.mjs answered no JSON"),
        (Node(stdout="[1]"), "units.mjs answered no JSON"),
        (Node(timeout=True), f"units.mjs took over {refactor_node.TIMEOUT} s"),
    ],
)
def test_a_script_that_breaks_says_how(tmp_path, env, node, said):
    """covers: E11-F10-01/AC-2"""
    with pytest.raises(LookupError, match=said):
        refactor_node.ask(tmp_path, "units", {}, _tools(node, env))


def test_what_is_missing_is_said(tmp_path, env):
    """covers: E11-F10-01/AC-2"""
    with pytest.raises(LookupError, match=r"this crissp has no nothing\.mjs"):
        refactor_node.ask(tmp_path, "nothing", {}, _tools(Node(), env))
    with pytest.raises(LookupError, match=r"need Node\.js 20 or newer"):
        refactor_node.ask(tmp_path, "units", {}, _tools(Node(), env, node=None))
    with pytest.raises(LookupError, match=r"need Node\.js 20 or newer"):
        refactor_node.ask(tmp_path, "units", {}, _tools(Node(), env, npm=None))
    with pytest.raises(LookupError, match="could not be installed"):
        refactor_node.ask(tmp_path, "units", {}, _tools(Node(), env, installs=1))


def test_npm_stays_off_stdout(tmp_path, capsys):
    """covers: E11-F10-01/AC-2"""
    ok = [sys.executable, "-c", "print('npm says this')"]
    bad = [sys.executable, "-c", "import sys; print('out'); sys.exit(3)"]
    assert refactor_node.quiet(ok, tmp_path) == 0
    assert refactor_node.quiet(bad, tmp_path) == 3
    said = capsys.readouterr()
    assert said.out == "" and "out" in said.err and "npm says this" not in said.err


def test_the_install_says_nothing_on_stdout(tmp_path, env, capsys):
    """covers: E11-F10-01/AC-2"""
    refactor_node.ask(tmp_path, "units", {}, _tools(Node(), env))
    said = capsys.readouterr()
    assert said.out == "" and "installed" in said.err
