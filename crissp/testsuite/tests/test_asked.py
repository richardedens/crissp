"""The product owner's yes to crissp approve, asked in their agent's own app (lib/asked.py, F-187): Claude Code's
AskUserQuestion and Mistral Vibe's ask_user_question. The model writes the question; the app writes the answer, as the
tool's result in its session log. Shapes from real sessions of both."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import asked
import sessionview as sv

ROOT = Path("/work/shop")
FILES = [("pyproject.toml", b"[tool.ruff]\n")]
CODE = asked.code(FILES, "ruff 0.17")
QUESTION = asked.question(FILES, "ruff 0.17")


def claude_session(projects: Path, *records: dict, name: str = "s1") -> Path:
    folder = sv.project_dir(ROOT, projects)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records))
    return path


def claude_answer(question: str, answer: str, sidechain: bool = False) -> dict:
    """A user record with the answer Claude Code wrote: toolUseResult.answers, keyed by the question."""
    return {
        "type": "user",
        "isSidechain": sidechain,
        "timestamp": "2026-11-29T10:00:00Z",
        "toolUseResult": {"questions": [{"question": question}], "answers": {question: answer}},
        "message": {"role": "user", "content": [{"type": "tool_result", "content": "answered"}]},
    }


def vibe_session(home: Path, sid: str, messages: list[dict], journal: list[dict] = (), where: Path = ROOT) -> Path:
    d = home / "logs" / "session" / "unified" / sid
    (d / "chunks").mkdir(parents=True)
    (d / "journal").mkdir()
    (d / "meta.json").write_text(
        json.dumps({"session_id": sid, "parent_session_id": None, "environment": {"working_directory": str(where)}})
    )
    (d / "chunks" / "c1.json").write_text(json.dumps([{"message": m, "source": "history"} for m in messages]))
    (d / "journal" / "0001.jsonl").write_text("".join(json.dumps(r) + "\n" for r in journal))
    return d


def vibe_answer(question: str, answer: str, cancelled: bool = False) -> dict:
    """The tool message Vibe wrote for ask_user_question: its text is JSON with the answers."""
    text = json.dumps({"answers": [{"question": question, "answer": answer, "isOther": False}], "cancelled": cancelled})
    return {"role": "tool", "name": "ask_user_question", "content": [{"type": "text", "text": text}]}


def test_the_code_is_bound_to_the_content_and_the_reason():
    assert CODE.startswith("A-") and len(CODE) == 10
    assert asked.code(FILES, "ruff 0.17") == CODE
    assert asked.code([("pyproject.toml", b"[tool.ruff]\nignore = []\n")], "ruff 0.17") != CODE
    assert asked.code(FILES, "another reason") != CODE
    assert asked.code([("pyproject.toml", None)], "ruff 0.17") != CODE  # a removal is its own content
    assert CODE in QUESTION and "pyproject.toml (its content now)" in QUESTION and "Why: ruff 0.17" in QUESTION
    assert "(removed)" in asked.question([("old.toml", None)], "gone")


def test_a_claude_code_answer_approve_is_the_yes(tmp_path):
    claude_session(tmp_path, {"type": "assistant"}, claude_answer(QUESTION, "Approve"))
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path, vibe_home=tmp_path / "v") == "Claude Code"


def test_any_question_crissp_asks_is_heard_the_same_way(tmp_path):  # E12-F2-06: a test's approval too
    asking = "crissp approve A-12345678: approve, as the product owner, these tests?"
    claude_session(tmp_path, claude_answer(asking, "Approve"))
    assert asked.heard(ROOT, asking, projects=tmp_path, vibe_home=tmp_path / "v") == "Claude Code"
    assert asked.heard(ROOT, asking + " more", projects=tmp_path, vibe_home=tmp_path / "v") is None


def test_a_vibe_answer_approve_is_the_yes(tmp_path):
    vibe_session(tmp_path, "v1", [{"role": "assistant", "content": "asking"}, vibe_answer(QUESTION, "Approve")])
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path / "c", vibe_home=tmp_path) == "Mistral Vibe"


def vibe_call(call_id: str, name: str = "ask_user_question") -> dict:
    """The model's tool call, as Vibe's journal keeps it mid-turn (a completion's parts)."""
    part = {"type": "tool_call", "id": call_id, "name": name, "arguments_json": "{}"}
    return {"type": "action_result", "payload": {"result": {"result": {"parts": [part]}}}}


def vibe_result(call_id: str, question: str, answer: str, cancelled: bool = False) -> dict:
    """The app's result of that call, as Vibe's journal keeps it mid-turn (shape of a real session, F-190)."""
    answers = {"answers": [{"question": question, "answer": answer, "isOther": False}], "cancelled": cancelled}
    result = {
        "_meta": {"approval": {"approvalSource": "config", "approvalType": "always", "decision": "execute"}},
        "content": [{"type": "text", "text": json.dumps(answers)}],
        "structured_content": answers,
        "type": "success",
    }
    inner = {"action_id": "a1", "call_id": call_id, "result": result, "type": "tool_succeeded"}
    return {"type": "action_result", "payload": {"action_id": "a1", "result": inner, "state": "succeeded"}}


def test_a_vibe_answer_still_in_the_journal_counts_too(tmp_path):
    """F-190: the turn that asks is not packed yet when the agent runs crissp approve again: the answer is the journal's
    action_result of the ask_user_question call (bound by its id), not yet a tool message."""
    vibe_session(tmp_path, "v1", [], journal=[vibe_call("wNc8esZ02"), vibe_result("wNc8esZ02", QUESTION, "Approve")])
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path / "c", vibe_home=tmp_path) == "Mistral Vibe"


def test_a_journal_answer_counts_only_as_the_question_tools_own_result(tmp_path):
    """Another tool's result that prints the same answers (a shell echoing them) is no answer, and nor is a result
    whose call is unknown or that failed."""
    echo = vibe_result("b1", QUESTION, "Approve")
    failed = vibe_result("q2", QUESTION, "Approve")
    failed["payload"]["result"]["type"] = "tool_failed"
    journal = [vibe_call("b1", "bash"), echo, vibe_result("q9", QUESTION, "Approve"), vibe_call("q2"), failed]
    vibe_session(tmp_path, "v1", [], journal=journal)
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path / "c", vibe_home=tmp_path) is None
    vibe_session(tmp_path, "v2", [], journal=[vibe_call("q3"), vibe_result("q3", QUESTION, "Approve", cancelled=True)])
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path / "c", vibe_home=tmp_path) is None


def test_anything_but_the_owners_approve_of_that_exact_question_is_no(tmp_path):
    projects, home = tmp_path / "c", tmp_path / "v"
    check = lambda: asked.answered(ROOT, FILES, "ruff 0.17", projects=projects, vibe_home=home)  # noqa: E731
    assert check() is None  # nothing asked
    claude_session(projects, claude_answer(QUESTION, "Not approved"), name="no")
    claude_session(projects, claude_answer(QUESTION, "Approve"), name="yes")
    assert check() is None  # a no for this code in any session: no
    (sv.project_dir(ROOT, projects) / "no.jsonl").unlink()
    assert check() == "Claude Code"
    (sv.project_dir(ROOT, projects) / "yes.jsonl").unlink()
    claude_session(projects, claude_answer(f"{CODE}: approve? (only formatting)", "Approve"))
    assert check() is None  # the code alone: the owner was not shown what they approve
    claude_session(projects, claude_answer(QUESTION, "Approve", sidechain=True), name="agent")
    assert check() is None  # a subagent's answer is no product owner's
    (sv.project_dir(ROOT, projects) / "agent.jsonl").unlink()
    vibe_session(home, "v1", [vibe_answer(QUESTION, "Approve", cancelled=True)])
    vibe_session(home, "v2", [vibe_answer(QUESTION, "Approve")], where=Path("/work/other"))
    own = json.dumps({"answers": [{"question": QUESTION, "answer": "Approve"}]})
    vibe_session(home, "v3", [{"role": "assistant", "content": [{"type": "text", "text": own}]}])
    assert check() is None  # cancelled, another project's session, a model's own text


def test_unreadable_logs_are_no_answer(tmp_path):
    folder = sv.project_dir(ROOT, tmp_path)
    folder.mkdir(parents=True)
    (folder / "s.jsonl").write_text("not json\n" + json.dumps({"type": "user", "toolUseResult": "text"}) + "\n")
    d = vibe_session(tmp_path / "v", "v1", [])
    (d / "chunks" / "c1.json").write_text("not json")
    broken = vibe_answer(QUESTION, "Approve") | {"content": [{"type": "text", "text": "not json"}]}
    (d / "chunks" / "c2.json").write_text(json.dumps([{"message": broken}, "not a dict"]))
    vibe_session(tmp_path / "v", "v2", [])
    (tmp_path / "v/logs/session/unified/v2/meta.json").write_text("[]")
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path, vibe_home=tmp_path / "v") is None
    assert asked.answered(ROOT, FILES, "ruff 0.17", projects=tmp_path / "none", vibe_home=tmp_path / "none") is None


def test_the_answers_are_read_from_where_each_app_keeps_them(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(asked, "claude_answers", lambda root, projects: seen.append(projects) or iter(()))
    monkeypatch.setattr(asked, "vibe_answers", lambda root, home: seen.append(home) or iter(()))
    monkeypatch.setenv("VIBE_HOME", str(tmp_path))
    assert asked.answered(ROOT, FILES, "ruff 0.17") is None
    assert seen == [sv.PROJECTS, tmp_path]


def test_the_question_to_ask_names_both_apps_and_the_options():
    said = asked.how_to_ask(QUESTION, "crissp approve pyproject.toml --why 'ruff 0.17'")
    assert "AskUserQuestion" in said and "ask_user_question" in said
    assert '"Approve"' in said and '"Not approved"' in said and QUESTION in said
    assert "run this again: crissp approve pyproject.toml" in said
