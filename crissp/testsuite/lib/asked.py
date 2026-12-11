"""The product owner's yes to crissp approve, asked in their agent's own app (F-187): no terminal needed.

The agent asks with its app's question tool (Claude Code: AskUserQuestion; Mistral Vibe: ask_user_question). The model
writes the question, but never the answer: the app writes what the product owner clicked, as the tool's result, in its
own session log. crissp approve reads it there:

    code(files, why)        A-xxxxxxxx: bound to each file's content now and the reason, so a yes holds for exactly
                            that (an edit after it, or another reason, is another code)
    question(files, why)    the one question to ask, with the code, the files and the reason, all of which must be in
                            the question the product owner answered
    answered(root, ...)     "Claude Code" or "Mistral Vibe" when the product owner chose "Approve" for that question in
                            a main session of this project, and no "Not approved" for it anywhere; else None
    heard(root, asking)     the same for any question crissp asks (a test's approval too: E12-F2-06)

What it is and is not: the agents' guard refuses an agent's writes into the session logs (lib/guards.py), and the
tripwire says one that got through (crissp check, the Activity page). An agent with a shell could still forge a log
line the way a person could; the backstop no agent reaches is the review of the pull request (approvals.json says
who approved what, and how).
Standard library only.
"""

import hashlib
import json
import os
from pathlib import Path

import sessionview as sv
import vibe
import vibesessions

YES, NO = "Approve", "Not approved"


def code(files: list[tuple[str, bytes | None]], why: str) -> str:
    h = hashlib.sha256(why.strip().encode())
    for rel, data in sorted(files, key=lambda f: f[0]):
        h.update(b"\0" + rel.encode() + b"\0" + (hashlib.sha256(data).digest() if data is not None else b"removed"))
    return "A-" + h.hexdigest()[:8]


def question(files: list[tuple[str, bytes | None]], why: str) -> str:
    listing = "".join(f"  {rel} ({'its content now' if data is not None else 'removed'})\n" for rel, data in files)
    return (
        f"crissp approve {code(files, why)}: approve, as the product owner, these changes to the gates?\n"
        f"{listing}Why: {why.strip()}"
    )


def how_to_ask(asking: str, again: str) -> str:
    return (
        "Not approved yet: the product owner says yes in your app's own question, never in a chat message. Ask them "
        f'with your question tool (Claude Code: AskUserQuestion; Mistral Vibe: ask_user_question), the options "{YES}" '
        f'and "{NO}", and exactly this question:\n\n{asking}\n\nWhen they choose {YES}, run this again: {again}'
    )


def _normal(text: str) -> str:
    return " ".join(str(text).split())


def claude_answers(root: Path, projects: Path):
    """(question, answer) of every AskUserQuestion Claude Code answered in this project's main sessions."""
    folder = sv.project_dir(root, projects)
    for path in sorted(folder.glob("*.jsonl")) if folder.is_dir() else []:
        for record in sv.records(path):
            result = record.get("toolUseResult") if isinstance(record, dict) else None
            if not isinstance(result, dict) or record.get("isSidechain"):
                continue
            answers = result.get("answers")
            yield from answers.items() if isinstance(answers, dict) else ()


def _vibe_results(node):
    """Every ask_user_question tool message anywhere in Vibe's records (its packed history, and a journal that has
    one)."""
    if isinstance(node, dict):
        if node.get("role") == "tool" and node.get("name") == "ask_user_question":
            yield node
        for value in node.values():
            yield from _vibe_results(value)
    elif isinstance(node, list):
        for value in node:
            yield from _vibe_results(value)


def _answers(data):
    """(question, answer) of a question tool's result: {"answers": [...], "cancelled": false}."""
    if isinstance(data, dict) and not data.get("cancelled"):
        for a in data.get("answers") or []:
            yield a.get("question"), a.get("answer")


def _vibe_pairs(message: dict):
    for part in message.get("content") or []:
        try:
            data = json.loads(part.get("text") or "") if isinstance(part, dict) else None
        except ValueError:
            continue
        yield from _answers(data)


def vibe_answers(root: Path, home: Path):
    """(question, answer) of every ask_user_question Vibe answered in this project's main sessions."""
    base = vibesessions.folder(home)
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        meta = vibesessions._json(d / "meta.json")
        if not isinstance(meta, dict) or meta.get("parent_session_id") or not vibesessions.belongs(meta, root):
            continue
        packed = [vibesessions._json(p) for p in sorted((d / "chunks").glob("*.json"))]
        journal = vibesessions.journal(d)
        for message in _vibe_results([packed, journal]):
            yield from _vibe_pairs(message)
        yield from _journal_pairs(journal)


def _results(journal: list[dict]) -> list[dict]:
    """The result of every action in a journal (a completion's parts, or a tool's call_id and output)."""
    return [(r.get("payload") or {}).get("result") or {} for r in journal if r.get("type") == "action_result"]


def _journal_pairs(journal: list[dict]):
    """F-190: a turn not packed yet keeps the answer as the journal's action_result of the call, bound to the
    ask_user_question call by its id (the model's tool_call part has the name, the app's result the call_id)."""
    results = _results(journal)
    parts = [part for result in results for part in (result.get("result") or {}).get("parts") or []]
    asks = {p.get("id") for p in parts if p.get("type") == "tool_call" and p.get("name") == "ask_user_question"}
    for result in results:
        if result.get("type") == "tool_succeeded" and result.get("call_id") in asks:
            yield from _answers((result.get("result") or {}).get("structured_content"))


def answered(
    root: Path, files: list[tuple[str, bytes | None]], why: str, *, projects: Path | None = None, vibe_home=None
) -> str | None:
    return heard(root, question(files, why), projects=projects, vibe_home=vibe_home)


def _given(asking: str, sources) -> dict[str, str]:
    """Every answer given to this question, with the app it was first given in: {answer: app}."""
    want = _normal(asking)
    said: dict[str, str] = {}
    for app, pairs in sources:
        for q, a in pairs:
            if want in _normal(q or ""):
                said.setdefault(_normal(a or ""), app)
    return said


def heard(root: Path, asking: str, *, projects: Path | None = None, vibe_home=None) -> str | None:
    """E12-F2-06: "Claude Code" or "Mistral Vibe" when the product owner chose Approve for this question (a gate's
    or a test's) in a main session of this project, and no other answer to it anywhere; else None."""
    sources = (
        ("Claude Code", claude_answers(root, sv.PROJECTS if projects is None else projects)),
        ("Mistral Vibe", vibe_answers(root, vibe.home(os.environ) if vibe_home is None else vibe_home)),
    )
    said = _given(asking, sources)
    return None if any(a != YES for a in said) else said.get(YES)
