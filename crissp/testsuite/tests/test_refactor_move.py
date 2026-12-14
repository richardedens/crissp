"""E11-F10-07: the refactor tools move and extract (lib/refactor_move.py). A file moved, or a top-level function,
component, hook or type taken out into its own file, with every import rewritten by TypeScript's language service
(frontend-lint/refactor/move.mjs and extract.mjs, tested with the real compiler in tests/move.test.mjs). Here: the
question checked, the compact answer, and the write: only with write: true, never outside the project or into crissp's
or the product owner's files, never when the result type-checks worse, and all or nothing."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_move
import refactor_node
import refactor_tools


class Node:
    """A stand-in for node running move.mjs or extract.mjs: what it was asked, and what it answers."""

    def __init__(self, answer: dict):
        self.answer = answer
        self.asked = []

    def __call__(self, argv, **kw):
        self.asked.append((Path(argv[1]).name, json.loads(kw["input"])))
        return subprocess.CompletedProcess(argv, 0, json.dumps(self.answer), "")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(refactor_node, "SCRIPTS", tmp_path / "scripts")
    (tmp_path / "scripts").mkdir()
    for script in ("move", "extract"):
        (tmp_path / "scripts" / f"{script}.mjs").write_text("// a stand-in")
    return {"CRISSP_CACHE": str(tmp_path / "cache"), "HOME": str(tmp_path)}


@pytest.fixture
def root(tmp_path):
    project = tmp_path / "shop"
    (project / "src" / "ui").mkdir(parents=True)
    (project / "src" / "ui" / "Button.ts").write_text("export const button = 1;\n")
    (project / "src" / "app.ts").write_text('import { button } from "./ui/Button";\n')
    return project


def _tools(node: Node, env: dict) -> refactor_node.Tools:
    found = {"npm": "/bin/npm", "node": "/bin/node"}
    return refactor_node.Tools(which=found.get, install=lambda argv, cwd: 0, run=node, env=env)


IMPORT = {
    "line": 1,
    "old": 'import { button } from "./ui/Button";',
    "new": 'import { button } from "./ui/forms/Button";',
}
MOVED = {
    "edits": [
        {"file": "src/app.ts", "hunks": [IMPORT]},
        {"file": "src/ui/forms/Button.ts", "from": "src/ui/Button.ts", "hunks": []},
    ],
    "files": [
        {"file": "src/app.ts", "text": 'import { button } from "./ui/forms/Button";\n'},
        {"file": "src/ui/forms/Button.ts", "text": "export const button = 1;\n"},
    ],
    "gone": ["src/ui/Button.ts"],
    "worse": [],
}
MOVE = {"file": "src/ui/Button.ts", "to": "src/ui/forms/Button.ts"}


WRITE = ("move", MOVE | {"write": True})


def _ask(root, env, answer, question=("move", MOVE)):
    """The tool's answer to a question (tool, args) when node answers this, and what node was asked."""
    node = Node(answer)
    said = refactor_move.answer(root, *question, _tools(node, env))
    return said, node.asked


def test_the_tools_say_when_an_agent_calls_them_and_take_only_their_fields():
    """covers: E11-F10-07 (no criterion: the Why, instead of editing imports by hand)"""
    assert [t["name"] for t in refactor_move.TOOLS] == ["move", "extract"]
    for tool in refactor_move.TOOLS:
        assert "instead of editing imports by hand" in tool["description"] and "dry run" in tool["description"]
        assert tool["inputSchema"]["additionalProperties"] is False
    extract = refactor_move.TOOLS[1]["inputSchema"]
    assert extract["required"] == ["file", "name", "to"] and "write" in extract["properties"]


def test_the_registry_offers_both():
    """covers: E11-F10-07/AC-1, AC-2 (offered through E11-F10-01)"""
    loaded = refactor_tools.loaded()
    assert [t["name"] for t in loaded["move"].TOOLS] == ["move", "extract"]


def test_a_dry_run_answers_the_edits_and_writes_nothing(root, env):
    """covers: E11-F10-07/AC-3"""
    said, asked = _ask(root, env, MOVED)
    assert asked == [("move.mjs", MOVE | {"check": False})]
    assert said.splitlines() == [
        "move src/ui/Button.ts → src/ui/forms/Button.ts: 2 files change",
        "src/app.ts",
        '  1: import { button } from "./ui/Button"; → import { button } from "./ui/forms/Button";',
        "src/ui/forms/Button.ts (moved from src/ui/Button.ts)",
        refactor_move.DRY,
    ]
    assert (root / "src" / "ui" / "Button.ts").exists() and not (root / "src" / "ui" / "forms").exists()


def test_with_write_every_text_is_written_and_the_moved_file_removed(root, env):
    """covers: E11-F10-07/AC-1, AC-4 (with write, a clean result is written)"""
    (root / "src" / "app.ts").chmod(0o750)
    said, asked = _ask(root, env, MOVED, WRITE)
    assert asked[0][1]["check"] is True
    assert (root / "src" / "app.ts").read_text() == 'import { button } from "./ui/forms/Button";\n'
    assert (root / "src" / "app.ts").stat().st_mode & 0o777 == 0o750
    assert (root / "src" / "ui" / "forms" / "Button.ts").read_text() == "export const button = 1;\n"
    assert not (root / "src" / "ui" / "Button.ts").exists()
    assert said.endswith("Written: 2 files; it type-checks no worse than before.")
    assert not [p for p in root.rglob("*") if ".crissp-" in p.name]


def test_an_extract_names_what_it_takes_out(root, env):
    """covers: E11-F10-07/AC-2, AC-3"""
    created = {"edits": [{"file": "src/ui/b.ts", "created": True, "hunks": []}], "files": [], "gone": []}
    said, asked = _ask(
        root, env, created, ("extract", {"file": "src/ui/Button.ts", "name": "button", "to": "src/ui/b.ts"})
    )
    assert asked == [
        ("extract.mjs", {"file": "src/ui/Button.ts", "to": "src/ui/b.ts", "name": "button", "check": False})
    ]
    assert said.splitlines()[:2] == [
        "extract button from src/ui/Button.ts → src/ui/b.ts: 1 files change",
        "src/ui/b.ts (new)",
    ]


def _unchanged(root):
    return {p: p.read_text() for p in root.rglob("*") if p.is_file()}


def test_a_result_that_type_checks_worse_writes_nothing_and_says_what(root, env):
    """covers: E11-F10-07/AC-4"""
    before = _unchanged(root)
    worse = [f"src/app.ts:{n}: Cannot find name 'x'." for n in range(1, 8)]
    said, _ = _ask(root, env, MOVED | {"worse": worse}, WRITE)
    assert "Nothing written: the result type-checks worse than before:" in said
    assert "src/app.ts:5: Cannot find name 'x'." in said and "src/app.ts:6:" not in said and "… 2 more" in said
    assert _unchanged(root) == before


@pytest.mark.parametrize(
    ("file", "why"),
    [
        ("../elsewhere.ts", "../elsewhere.ts would be outside the project"),
        ("crissp/backlog/E1-x.ts", "crissp/backlog/E1-x.ts is crissp's or the product owner's"),
        (".githooks/pre-commit", ".githooks/pre-commit is crissp's or the product owner's"),
    ],
)
def test_an_edit_outside_the_project_or_into_crissps_files_writes_nothing(root, env, file, why):
    """covers: E11-F10-07/AC-4"""
    before = _unchanged(root)
    answer = MOVED | {"files": [*MOVED["files"], {"file": file, "text": "x"}]}
    said, _ = _ask(root, env, answer, WRITE)
    assert f"Nothing written: {why}" in said
    assert _unchanged(root) == before and not (root.parent / "elsewhere.ts").exists()


def test_a_removal_is_held_to_the_same_guard(root, env):
    """covers: E11-F10-07/AC-4"""
    said, _ = _ask(root, env, MOVED | {"gone": ["crissp/CRISSP.md"]}, WRITE)
    assert "Nothing written: crissp/CRISSP.md is crissp's" in said


def test_a_write_that_fails_halfway_leaves_every_file_as_it_was(root, env):
    """covers: E11-F10-07/AC-4"""
    (root / "blocked").write_text("a file where a folder would be")
    before = _unchanged(root)
    answer = MOVED | {"files": [*MOVED["files"], {"file": "blocked/c.ts", "text": "x"}]}
    said, _ = _ask(root, env, answer, WRITE)
    assert "Nothing written: " in said
    assert _unchanged(root) == before


def test_a_long_answer_stays_compact(root, env):
    """covers: E11-F10-07/AC-3"""
    long = {"line": 3, "old": "x" * 200, "new": "a\n  b\n"}
    many = [{"file": f"src/f{n}.ts", "hunks": [long] * 5} for n in range(40)]
    said, _ = _ask(root, env, {"edits": many, "files": [], "gone": []})
    assert len(said) < 2000
    assert "  … 2 more changes" in said and f"  3: {'x' * 69}… → a ⏎ b" in said
    assert "more files (" in said.splitlines()[-2]


@pytest.mark.parametrize(
    ("args", "why"),
    [
        ({"file": "src/app.py", "to": "src/b.py"}, "Python comes with E11-F10-10"),
        ({"file": "src/app.css", "to": "src/b.css"}, r"is no frontend file \(.ts, .tsx, .js, .jsx, .mjs, .cjs\)"),
        ({"to": "src/b.ts"}, "file: a path in the project"),
        ({"file": "src/app.ts", "to": "../b.ts"}, "to: ../b.ts is outside the project"),
        ({"file": "src/app.ts", "to": "src/b.ts", "into": "x"}, "move takes file, to and write; not into"),
        ({"file": "src/app.ts", "to": "src/b.ts", "write": "yes"}, "write: true or false"),
        ({"file": "src/app.ts", "to": "src/app.ts"}, "to is the file itself"),
        ({"file": "src/app.ts", "to": "src/ui/Button.ts"}, "src/ui/Button.ts is already there"),
    ],
)
def test_a_wrong_move_is_said(root, env, args, why):
    """covers: E11-F10-07 (no criterion: the question is checked)"""
    with pytest.raises(ValueError, match=why):
        refactor_move.answer(root, "move", args, _tools(Node({}), env))


@pytest.mark.parametrize("name", [None, "", "two words", "1st"])
def test_an_extract_needs_a_name(root, env, name):
    """covers: E11-F10-07 (no criterion: the question is checked)"""
    args = {"file": "src/app.ts", "to": "src/b.ts"} | ({} if name is None else {"name": name})
    with pytest.raises(ValueError, match="name: the name of a top-level function"):
        refactor_move.answer(root, "extract", args, _tools(Node({}), env))


def test_an_extract_may_go_into_a_file_that_is_there(root, env):
    """covers: E11-F10-07/AC-2"""
    answer = {"edits": [], "files": [], "gone": []}
    said, _ = _ask(root, env, answer, ("extract", {"file": "src/app.ts", "name": "$app", "to": "src/ui/Button.ts"}))
    assert said.startswith("extract $app from src/app.ts → src/ui/Button.ts: 0 files change")


def test_what_is_missing_is_said(root, env):
    """covers: E11-F10-07 (no criterion: what is missing is said, as E11-F10-01/AC-2)"""
    with pytest.raises(LookupError, match=r"src/none\.ts is not there"):
        refactor_move.answer(root, "move", {"file": "src/none.ts", "to": "src/b.ts"}, _tools(Node({}), env))
    with pytest.raises(ValueError, match="unknown tool split"):
        refactor_move.answer(root, "split", {}, _tools(Node({}), env))


def test_it_says_nothing_on_stdout(root, env, capsys):
    """covers: E11-F10-07 (no criterion: the crissp tool's MCP channel stays clean)"""
    _ask(root, env, MOVED, WRITE)
    assert capsys.readouterr().out == ""
