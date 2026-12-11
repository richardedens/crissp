"""crissp/testsuite/lib/practices.py (E11-F4-03..05): the building practices are put in front of the agent at the moment
it starts to write, not only refused after: the short card when a session starts and when work is picked up, the card
of a kind of file (and the scores of the functions in it) the first time the session touches that kind. Claude Code and
Mistral Vibe get the same, each in its own hook format. Lizard is stood in: never a real run in a test."""

import io
import json
import re
import sys
import tomllib
from pathlib import Path

import pytest
from gitrepo import git
from lizard_kit import python_lizard

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import limits
import practices

KNOT = "def knot(a):\n" + "".join(f"    if a == {n}:\n        a += {n}\n" for n in range(20)) + "    return a\n"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"audit": {"quality": {"paths": ["app"]}}}))
    (tmp_path / "app").mkdir()
    (tmp_path / "app/orders.py").write_text(KNOT)
    (tmp_path / "app/Cart.tsx").write_text("export const Cart = () => null;\n")
    return tmp_path


def hook(repo, agent: str, event: str, payload: dict, *, lizard=python_lizard) -> dict | None:
    """What the hook writes for this payload, as JSON (None: nothing)."""
    out = io.StringIO()
    stdin = io.StringIO(json.dumps({"session_id": "s1", "cwd": str(repo), **payload}))
    assert practices.main([f"--{agent}", event], {"CRISSP_ROOT": str(repo)}, stdin=stdin, out=out, lizard=lizard) == 0
    return json.loads(out.getvalue()) if out.getvalue().strip() else None


def context(said: dict | None) -> str:
    return said["hookSpecificOutput"]["additionalContext"]


def test_the_card_is_the_limits_from_the_one_table_and_how_to_stay_within_them(repo):
    card = practices.card(repo)
    assert limits.readable_code() in card and "crissp/CRISSP.md" in card
    assert len(card) <= practices.BUDGET


def test_a_session_starts_with_the_card(repo):
    said = hook(repo, "claude", "session_start", {"hook_event_name": "SessionStart", "source": "startup"})
    assert said["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert context(said) == practices.card(repo)


def test_picking_up_work_brings_the_card_and_asks_for_the_shape_first(repo):
    for prompt in ("build E11-F4-03", "crissp: help me with build", "move E2-F1-01 to doing"):
        said = hook(repo, "claude", "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": prompt})
        assert practices.card(repo) in context(said) and "shape" in context(said), prompt
    assert hook(repo, "claude", "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "what time is it"}) is None


# E12-F1-02 (D-08): the PBI picked up brings exactly the rules of the standard it names, within a budget
RULES = "".join(
    f"- **[MT-DB-{n:03}] MUST** Rule number {n} of the tenancy chapter, said in a full sentence.\n" for n in range(60)
)
ITEM = (
    "# E2 · Shop\n\n## E2-F1 · Orders  [todo]\n\n### E2-F1-01 · Invoices  [todo] [M]\nWhy        w\n"
    "Standards  MT-DB-001,\n           MT-DB-002\nDepends    —\n\n### E2-F1-02 · All of them  [todo] [M]\n"
    "Standards  07\n\n### E2-F1-03 · Old  [todo] [S]\nWhy        w\n"
)


@pytest.fixture
def planned(repo):
    (repo / "crissp/standards").mkdir(parents=True)
    (repo / "crissp/standards/07-multi-tenancy.md").write_text(RULES)
    (repo / "crissp/backlog").mkdir(parents=True)
    (repo / "crissp/backlog/E2-shop.md").write_text(ITEM)
    return repo


def test_picking_up_a_pbi_brings_the_standards_it_names(planned):
    said = context(
        hook(planned, "claude", "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": "build e2-f1-01"})
    )
    assert "The standards E2-F1-01 names:" in said and "[MT-DB-000]" not in said
    assert "[MT-DB-001] MUST Rule number 1" in said and "[MT-DB-002]" in said and "more: the crissp tool" not in said
    doing = {"tool_name": "mcp__crissp__item", "tool_input": {"id": "E2-F1-02", "status": "doing"}}
    said = context(hook(planned, "claude", "post_tool", doing))
    assert "[MT-DB-000]" in said and "more: the crissp tool standards with item E2-F1-02" in said
    rules = said.split("The standards E2-F1-02 names:\n")[1].split("\n")
    assert len("\n".join(rules[:-1])) <= practices.STANDARDS_BUDGET
    for prompt in ("build E2-F1-03", "build E9-F9-09", "crissp: help me with build"):
        said = context(hook(planned, "claude", "prompt", {"hook_event_name": "UserPromptSubmit", "prompt": prompt}))
        assert "The standards" not in said and "shape" in said, prompt


def test_moving_an_item_to_doing_brings_the_card_and_asks_for_the_shape_first(repo):
    for tool in ("mcp__crissp__item", "mcp_crissp.item"):  # Claude Code's name for the crissp tool, and Vibe's
        doing = {
            "hook_event_name": "PostToolUse",
            "tool_name": tool,
            "tool_input": {"id": "E2-F1-01", "status": "doing"},
        }
        said = context(hook(repo, "claude", "post_tool", doing))
        assert practices.card(repo) in said and "shape" in said, tool
    review = {"tool_name": "mcp__crissp__item", "tool_input": {"id": "E2-F1-01", "status": "review"}}
    assert hook(repo, "claude", "post_tool", review) is None


def test_the_first_file_of_a_kind_brings_its_card_and_its_scores_once_per_session(repo):
    read = {
        "hook_event_name": "PostToolUse",
        "tool_name": "Read",
        "tool_input": {"file_path": str(repo / "app/orders.py")},
    }
    first = context(hook(repo, "claude", "post_tool", read))
    assert practices.CARDS["python"] in first
    assert "app/orders.py::knot is cyclomatic complexity 21 (limit 15)" in first
    assert "touched means simpler" in first and len(first) <= practices.BUDGET
    assert hook(repo, "claude", "post_tool", read) is None  # the second time: nothing, no tokens spent
    tsx = {**read, "tool_name": "Edit", "tool_input": {"file_path": "app/Cart.tsx"}}  # a path the project names
    assert practices.CARDS["react"] in context(hook(repo, "claude", "post_tool", tsx))
    other = {**read, "session_id": "s2"}
    assert practices.CARDS["python"] in context(hook(repo, "claude", "post_tool", other))  # a new session: again


def test_a_file_crissp_cannot_place_or_read_brings_nothing(repo):
    for tool_input in ({"file_path": str(repo / "README.md")}, {}, {"file_path": "/elsewhere/x.py"}, "not a dict"):
        said = hook(repo, "claude", "post_tool", {"hook_event_name": "PostToolUse", "tool_input": tool_input})
        assert said is None, tool_input
    new = {"hook_event_name": "PostToolUse", "tool_input": {"file_path": str(repo / "app/new.css")}}
    assert context(hook(repo, "claude", "post_tool", new)) == practices.CARDS["css"]  # no file yet: the card alone


def test_a_lizard_that_cannot_run_leaves_the_card_without_scores(repo):
    def broken(files):
        raise practices.quality.QualityError("lizard could not run")

    read = {"hook_event_name": "PostToolUse", "tool_input": {"file_path": str(repo / "app/orders.py")}}
    assert context(hook(repo, "claude", "post_tool", read, lizard=broken)) == practices.CARDS["python"]


def test_a_project_adds_its_own_practices_to_a_card_and_never_removes_crissps(repo):
    (repo / "crissp/practices").mkdir()
    (repo / "crissp/practices/python.md").write_text("Money is Decimal, never float.\n")
    said = context(hook(repo, "claude", "post_tool", {"tool_input": {"file_path": "app/x.py"}}))
    assert said == practices.CARDS["python"] + "\nThis project: Money is Decimal, never float."


def test_the_project_s_stricter_limits_name_the_scores(repo):
    (repo / "crissp/testsuite/suites.json").write_text(
        json.dumps({"audit": {"quality": {"paths": ["app"]}}, "complexity": {"limits": {"ccn": 12}}})
    )
    small = "def small(a):\n" + "".join(f"    if a == {n}:\n        a += {n}\n" for n in range(13)) + "    return a\n"
    (repo / "app/small.py").write_text(small)
    said = context(hook(repo, "claude", "post_tool", {"tool_input": {"file_path": "app/small.py"}}))
    assert "app/small.py::small is cyclomatic complexity 14 (limit 12)" in said
    (repo / "crissp/testsuite/suites.json").write_text("{not json")
    assert practices.held(repo) == limits.CRISSP  # a broken suites.json: crissp's own limits


def test_what_cannot_be_read_is_left_to_the_agent(repo, capsys):
    out = io.StringIO()
    for stdin in ("not json", "[1, 2]"):
        assert practices.main(["--claude", "session_start"], {}, stdin=io.StringIO(stdin), out=out) == 0
    assert out.getvalue() == ""
    for wrong in (["--claude"], ["--codex", "session_start"], ["--claude", "nap"]):
        assert practices.main(wrong, {}, stdin=io.StringIO("{}")) == 2
    assert "usage: crissp practices" in capsys.readouterr().out


def test_the_hooks_root_is_the_payload_s_project_else_crissp_root(repo, tmp_path_factory):
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    assert practices.root_of({"cwd": str(repo / "app")}, {}) == repo.resolve()  # by its crissp/ folder
    assert practices.root_of({}, {"CRISSP_ROOT": str(repo)}) == repo.resolve()
    assert practices.root_of({"cwd": str(elsewhere)}, {"CRISSP_ROOT": str(repo)}) == repo.resolve()


def test_claude_code_gets_the_practices_hooks_next_to_its_guard_never_doubled():
    line = "uvx crissp==9.9.9 guard"
    settings = practices.claude_settings(
        {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}}, line
    )
    hooks = settings["hooks"]
    assert hooks["SessionStart"][0]["hooks"][0]["command"] == "uvx crissp==9.9.9 practices --claude session_start"
    assert hooks["UserPromptSubmit"][0]["hooks"][0]["command"].endswith("practices --claude prompt")
    assert hooks["PostToolUse"][0]["matcher"] == "Read|Write|Edit|MultiEdit|mcp__crissp__item"
    assert hooks["PreToolUse"][0]["hooks"][0]["command"] == line  # crissp's guard, as guards.py writes it
    assert hooks["Stop"][0]["hooks"][0]["command"] == "mine"  # the project's own hooks stay
    assert practices.claude_settings(settings, line) == settings  # written again: the same, never doubled


def test_vibe_gets_the_same_in_its_own_format(repo):
    """E11-F4-04: Vibe reads hook_specific_output.additional_context (session_start, pre_agent and post_tool alike)."""
    said = hook(repo, "vibe", "session_start", {"hook_event_name": "session_start"})
    assert said == {"hook_specific_output": {"additional_context": practices.card(repo)}}
    picked = hook(repo, "vibe", "pre_agent", {"hook_event_name": "pre_agent", "prompt": "build E11-F4-04"})
    assert "shape" in picked["hook_specific_output"]["additional_context"]


SMALL = "def knot(a):\n    if a:\n        return 1\n    return 0\n"


def committed(repo):
    git(repo, "init", "-q")
    (repo / "app/orders.py").write_text(SMALL)
    (repo / "app/old.py").write_text(KNOT.replace("knot", "legacy"))
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "first")
    return repo


def test_a_turn_that_grew_a_function_is_sent_back_with_how_to_split_it(repo):
    """E11-F4-05: Claude Code's Stop hook (and Vibe's post_agent, E11-F4-04): the per-function judgement (lib/touch.py)
    on what the session changed and did not commit; a new or grown knot sends the turn back, once."""
    committed(repo)
    (repo / "app/orders.py").write_text(KNOT)
    said = hook(repo, "claude", "stop", {"hook_event_name": "Stop", "stop_hook_active": False})
    assert said["decision"] == "block"
    assert "app/orders.py::knot was within the limits and now is not" in said["reason"]
    assert practices.touch.ADVICE in said["reason"]  # how to split it
    again = {"hook_event_name": "Stop", "stop_hook_active": True}  # the retried turn: the commit hook holds the line
    assert hook(repo, "claude", "stop", again) is None
    vibe = hook(repo, "vibe", "post_agent", {"hook_event_name": "post_agent"})
    assert vibe["decision"] == "deny" and "app/orders.py::knot" in vibe["reason"]


def test_a_turn_that_leaves_old_debt_alone_goes_through(repo):
    committed(repo)
    (repo / "app/notes.md").write_text("words\n")
    (repo / "app/orders.py").write_text(SMALL + "\n\ndef other(b):\n    return b\n")
    assert hook(repo, "claude", "stop", {"hook_event_name": "Stop"}) is None
    assert hook(repo, "claude", "stop", {"hook_event_name": "SubagentStop"}) is None


def test_claude_code_checks_each_turn_and_each_agent_s_turn():
    hooks = practices.claude_settings({}, "crissp guard")["hooks"]
    for name in ("Stop", "SubagentStop"):
        assert hooks[name][0]["hooks"][0]["command"] == "crissp practices --claude stop", name


def test_a_write_that_adds_a_suppression_is_denied_before_it_lands(repo):
    """E11-F4-04 (E11-F3-01): never silenced: the pre-tool hook denies a write or an edit that adds a suppression
    comment to code; prose that names one, and a write that adds none, go through."""
    (repo / "app/orders.py").write_text(SMALL)
    write = {"file_path": str(repo / "app/orders.py"), "content": SMALL + "x = 1  # noqa: C901\n"}
    said = hook(
        repo, "claude", "pre_tool", {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": write}
    )
    out = said["hookSpecificOutput"]
    assert out["permissionDecision"] == "deny" and "app/orders.py adds # noqa" in out["permissionDecisionReason"]
    edit = {"file_path": "app/orders.py", "old_string": "return 0", "new_string": "return 0  # pragma: no cover"}
    vibe = hook(repo, "vibe", "pre_tool", {"tool_name": "file_system.edit", "tool_input": edit})
    assert vibe["decision"] == "deny" and "pragma: no cover" in vibe["reason"]
    many = {"file_path": "app/orders.py", "edits": [{"old_string": "a", "new_string": "a  # type: ignore"}]}
    assert hook(repo, "claude", "pre_tool", {"tool_name": "MultiEdit", "tool_input": many}) is not None
    prose = {"file_path": "app/README.md", "content": "We never write # noqa.\n"}
    assert hook(repo, "claude", "pre_tool", {"tool_name": "Write", "tool_input": prose}) is None
    clean = {"file_path": "app/orders.py", "content": SMALL + "y = 2\n"}
    assert hook(repo, "claude", "pre_tool", {"tool_name": "Write", "tool_input": clean}) is None
    assert hook(repo, "claude", "pre_tool", {"tool_name": "Write", "tool_input": {"content": "# noqa"}}) is None


def test_crissps_own_checkout_writes_its_suppression_tests(repo, monkeypatch):
    monkeypatch.setattr(practices.guards, "is_engine", lambda root: True)  # crissp itself is held by its review
    write = {"file_path": "app/x.py", "content": "x = 1  # noqa\n"}
    assert hook(repo, "claude", "pre_tool", {"tool_name": "Write", "tool_input": write}) is None


def test_vibe_gets_every_hook_in_a_hooks_file_vibe_accepts():
    """E11-F4-04: .vibe/hooks.toml carries crissp's guard and the practices: session_start, pre_agent and post_agent
    for the main agent, post_tool on the file tools and the item tool, pre_tool against suppressions (strict)."""
    text = practices.vibe_hooks('uvx "crissp==9.9.9" guard')
    hooks = tomllib.loads(text)["hooks"]
    by = {h["name"]: h for h in hooks}
    assert by["crissp-guard"]["type"] == "pre_tool"
    assert {h["type"] for h in hooks} == {"pre_tool", "session_start", "pre_agent", "post_tool", "post_agent"}
    for h in hooks:
        assert set(h) <= {"name", "type", "command", "match", "timeout", "strict", "description"}, h
        assert h["command"].strip() and (h.get("match") is None or h["match"].strip())
        assert not h.get("strict") or h["type"] in {"pre_tool", "post_tool", "pre_agent"}, h  # Vibe refuses others
    assert by["crissp-practices-post_agent"]["match"] == "main"
    assert by["crissp-practices-post_agent"]["command"] == 'uvx "crissp==9.9.9" practices --vibe post_agent'
    assert by["crissp-practices-pre_tool"]["strict"] is True
    tools = by["crissp-practices-post_tool"]["match"].removeprefix("re:")
    for name in ("file_system.read_file", "file_system.write_file", "file_system.edit", "mcp_crissp.item"):
        assert re.fullmatch(tools, name), name
    assert not re.fullmatch(tools, "file_system.bash")


def test_claude_code_denies_a_suppression_before_the_write():
    hooks = practices.claude_settings({}, "crissp guard")["hooks"]["PreToolUse"]
    mine = [h for h in hooks if "practices" in h["hooks"][0]["command"]]
    assert mine == [
        {
            "matcher": "Write|Edit|MultiEdit",
            "hooks": [{"type": "command", "command": "crissp practices --claude pre_tool", "timeout": 60}],
        }
    ]
