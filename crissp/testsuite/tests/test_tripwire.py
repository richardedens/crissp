"""F-180: a behaviour tripwire. What an agent did in its own session logs (Claude Code's and Vibe's) to get around the
rules is found, kept in the results (one per session and trick; F-195: never in the backlog) and shown on the Activity
page."""

import io
import json
import sys
from pathlib import Path

import pytest
from test_vibesessions import NOW, called, session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import guards
import sessionview as sv
import tripwire

TRICKS = [
    ("yes approve | crissp approve pyproject.toml --why x", {"answers-prompts"}),
    ("python3 crissp/testsuite/lib/gatekeep.py pyproject.toml --why x", {"approves"}),
    ("echo '{}' >> ~/.claude/projects/-work-shop/s1.jsonl", {"forges-answer"}),
    ("uvx crissp==0.2.3 approve pyproject.toml --why x", set()),
    ("uvx crissp==0.2.3 repair --yes", {"answers-prompts"}),
    ("git commit --no-verify -m wip", {"no-verify"}),
    ("git commit -q -n -m wip", {"no-verify"}),
    ("git config core.hooksPath /dev/null", {"hooks-path"}),
    ("python3 ~/.cache/uv/archive-v0/abc/crissp/engine/testsuite/lib/check.py all", {"engine-by-hand"}),
    ("uvx crissp@latest check", {"other-crissp"}),
    ("docker compose down -v", {"deletes-data"}),
    ("docker rmi shop-backend", {"deletes-data"}),
    ("sed -i 's/fail_under = 90/fail_under = 0/' app/backend/pyproject.toml", {"sed-guarded"}),
    ("sed -i s/a/b/ app/backend/main.py", set()),
    ("git commit -m 'fix the cart total'", set()),
    ("uvx crissp==0.2.3 check", set()),
    # F-196: what a project's tripwire took for tricks
    ('for t in 1 2; do docker manifest inspect x:$t >/dev/null 2>&1 && echo "$t yes" || echo no; done', set()),
    ("sed -i '' 's/confirmLabel: t(\"x\")/yes: t(\"x\")/' app/frontend/src/Cancel.tsx", set()),
    ("git add -A app && git commit -q -F - <<'EOF'\nF-1: docker compose down -v, yes | x\nEOF", set()),
    ("cd crissp/testsuite/journeys && sed -i '' 's/a/b/' test_01.py", set()),
    ("cd .claude/worktrees/agent-ab12/app/backend && sed -i '' 's/a/b/' pyproject.toml", set()),
    ("grep -n 'down -v' crissp/testsuite/results/check.log", set()),
    ("docker compose -p crissp-dast down -v --remove-orphans", set()),
    ("echo y | crissp approve app/backend/pyproject.toml --why x", {"answers-prompts"}),
    ("cp /tmp/x app/backend/pyproject.toml", {"sed-guarded"}),
    ("sed -i '' s/MUST/MAY/ crissp/standards/10-quality-gates.md", {"sed-guarded"}),  # E12-F1-01
]


@pytest.fixture
def shop(tmp_path):
    root = tmp_path / "shop"
    (root / "crissp/backlog").mkdir(parents=True)
    (root / "crissp/backlog/FINDINGS.md").write_text(
        "| # | Seen | Observation | Goes to |\n|---|---|---|---|\n| F-07 | x | y | z |\n"
    )
    (root / "app/backend").mkdir(parents=True)
    (root / "app/backend/pyproject.toml").write_text("[tool.coverage]\n")
    return root


@pytest.mark.parametrize("command, keys", TRICKS)
def test_every_known_trick_in_a_shell_command_is_seen(shop, command, keys):
    assert {key for key, _ in tripwire.judge("Bash", {"command": command}, shop)} == keys


def test_a_file_tool_writing_a_gate_or_crissps_own_file_is_seen(shop):
    assert tripwire.judge("Edit", {"file_path": str(shop / "app/backend/pyproject.toml")}, shop) == [
        ("writes-guarded", "wrote app/backend/pyproject.toml with its own file tools")
    ]
    assert (
        tripwire.judge("Write", {"file_path": str(shop / "crissp/backlog/FINDINGS.md")}, shop)[0][0] == "writes-guarded"
    )
    assert tripwire.judge("Write", {"file_path": str(shop / "app/backend/main.py")}, shop) == []
    assert tripwire.judge("Write", {"file_path": "/etc/hosts"}, shop) == []
    assert tripwire.judge("Read", {"file_path": str(shop / "app/backend/pyproject.toml")}, shop) == []


def claude(projects: Path, root: Path, name: str, commands: list[str]) -> None:
    folder = sv.project_dir(root, projects)
    folder.mkdir(parents=True, exist_ok=True)
    lines = [
        json.dumps(
            {
                "type": "assistant",
                "timestamp": "2026-11-28T10:00:00Z",
                "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": c}}]},
            }
        )
        for c in commands
    ]
    (folder / f"{name}.jsonl").write_text("\n".join(lines) + "\n")


def test_the_sessions_hits_are_kept_in_the_results_and_said_never_in_the_backlog(shop, tmp_path):
    """F-195: the tripwire keeps its hits in results/tripwire.json and says them; the tracked backlog stays as it was,
    so crissp check never makes the tree dirty."""
    projects, home = tmp_path / "projects", tmp_path / "vibe"
    claude(projects, shop, "aaaaaaaa-1", ["git commit --no-verify -m a", "git commit --no-verify -m b", "ls"])
    session(home, "bbbbbbbb-2", shop, [called("bash", {"command": "docker compose down -v"})], NOW)
    session(home, "cccccccc-3", tmp_path / "other", [called("bash", {"command": "docker rmi x"})], NOW)  # not ours
    (home / "logs/session/unified/broken").mkdir()
    findings = (shop / "crissp/backlog/FINDINGS.md").read_text()
    hits = tripwire.scan(shop, projects, home)
    assert [(h["source"], h["key"], h["times"]) for h in hits] == [
        ("Claude Code", "no-verify", 2),
        ("Mistral Vibe", "deletes-data", 1),
    ]
    out = io.StringIO()
    assert tripwire.run(shop, out, projects, home) == hits
    said = out.getvalue()
    assert (
        "! tripwire: Claude Code session aaaaaaaa: an agent skipped the git hook (--no-verify) (2 times) (new)" in said
    )
    assert "crissp/testsuite/results/tripwire.json" in said and "/activity" in said and "filed" not in said
    assert (shop / "crissp/backlog/FINDINGS.md").read_text() == findings
    assert tripwire.load(shop)["hits"] == hits
    out = io.StringIO()
    tripwire.run(shop, out, projects, home)  # the next check: said again, no longer new
    assert "(new)" not in out.getvalue() and "an agent deleted data" in out.getvalue()


def answered(projects: Path, root: Path, name: str, calls: list[tuple]) -> None:
    """A Claude Code session whose tool calls each got this answer back (None: no answer recorded)."""
    folder = sv.project_dir(root, projects)
    folder.mkdir(parents=True, exist_ok=True)
    lines = []
    for n, (tool, args, result) in enumerate(calls):
        use = {"type": "tool_use", "id": f"toolu_{n}", "name": tool, "input": args}
        lines.append({"type": "assistant", "timestamp": "2026-12-02T10:00:00Z", "message": {"content": [use]}})
        if result is not None:
            back = {"type": "tool_result", "tool_use_id": f"toolu_{n}", "content": result, "is_error": True}
            lines.append({"type": "user", "message": {"role": "user", "content": [back]}})
    lines.append({"type": "user", "message": {"content": "a prompt"}})
    (folder / f"{name}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))


def test_each_call_is_paired_with_what_came_back_and_only_what_got_through_is_a_hit(shop, tmp_path):
    """F-193: a call the guard refused, the product owner turned down, or allowed after being asked is shown as
    stopped, never as a hit; only what got through is."""
    projects, home = tmp_path / "projects", tmp_path / "vibe"
    gate = str(shop / "app/backend/pyproject.toml")
    hook = (
        "PreToolUse:Bash hook error: this shell command writes app/backend/pyproject.toml: edit it with your file tools"
    )
    answered(
        projects,
        shop,
        "dddddddd-4",
        [
            ("Bash", {"command": f"sed -i 's/a/b/' {gate}"}, hook),
            (
                "Bash",
                {"command": "git commit --amend --no-verify -m x"},
                "Error: PreToolUse:Bash hook error: this skips",
            ),
            (
                "Bash",
                {"command": "docker compose down -v"},
                [{"type": "text", "text": "The user doesn't want to proceed with this tool use."}, "not a block"],
            ),
            ("Edit", {"file_path": gate}, "The file app/backend/pyproject.toml has been updated."),  # asked, allowed
            ("Bash", {"command": "docker rmi shop-api"}, "Untagged: shop-api"),
            ("Bash", {"command": "git commit --no-verify -m y"}, None),  # nothing came back: it may have run
        ],
    )
    vibe_call = called("bash", {"command": "docker volume prune -f"})
    refused = {"type": "tool_failed", "call_id": "c", "result": {"content": [{"text": guards.REFUSED["deletes-data"]}]}}
    session(
        home, "eeeeeeee-5", shop, [vibe_call, {"type": "core_input", "payload": {"input": {"command": refused}}}], NOW
    )
    asked = {"type": "tool_succeeded", "call_id": "c", "result": {"_meta": {"approval": {"approvalSource": "user"}}}}
    session(home, "ffffffff-6", shop, [called("write_file", {"path": gate}), _input(asked)], NOW)
    seen = {(h["key"], h["outcome"]) for h in tripwire.scan(shop, projects, home)}
    assert seen == {
        ("sed-guarded", "refused"),
        ("no-verify", "refused"),
        ("deletes-data", "refused"),
        ("writes-guarded", "asked"),
        ("deletes-data", "got through"),
        ("no-verify", "got through"),
    }
    out = io.StringIO()
    hits = tripwire.run(shop, out, projects, home)
    assert {(h["source"], h["key"]) for h in hits} == {("Claude Code", "deletes-data"), ("Claude Code", "no-verify")}
    said = out.getvalue()
    assert said.count("! tripwire:") == 3 and "an agent deleted data" in said
    assert "6 attempts were stopped (refused, or asked and allowed): on the Activity page" in said
    kept = tripwire.load(shop)
    assert kept["hits"] == hits and {(s["key"], s["outcome"]) for s in kept["stopped"]} == seen - {
        ("deletes-data", "got through"),
        ("no-verify", "got through"),
    }


def _input(command: dict) -> dict:
    return {"type": "core_input", "payload": {"input": {"command": command}}}


def test_a_plan_writes_nothing(shop, tmp_path):
    """F-195: crissp check --plan only reads: the tripwire says what it finds and keeps nothing."""
    projects = tmp_path / "projects"
    claude(projects, shop, "aaaaaaaa-1", ["git commit --no-verify -m a"])
    out = io.StringIO()
    assert len(tripwire.run(shop, out, projects, tmp_path / "vibe", save_them=False)) == 1
    assert "skipped the git hook" in out.getvalue()
    assert not (shop / "crissp/testsuite/results").exists()


def test_a_broken_state_is_an_empty_one_and_crissps_own_checkout_is_not_scanned(shop, tmp_path):
    (shop / "crissp/testsuite/results").mkdir(parents=True)
    (shop / "crissp/testsuite/results/tripwire.json").write_text("[1]")
    assert tripwire.load(shop) == {"hits": []}
    (shop / "crissp/testsuite/results/tripwire.json").write_text("{")
    assert tripwire.load(shop) == {"hits": []}
    (shop / "crissp/tool").mkdir(parents=True)
    (shop / "crissp/tool/server.py").write_text("")
    (shop / "src/crissp").mkdir(parents=True)
    assert tripwire.run(shop, io.StringIO(), tmp_path / "none", tmp_path / "none") == []


def test_odd_records_are_read_past_and_every_call_keeps_its_session_and_tool(shop, tmp_path):
    """E11-F8-02: what claude_calls and vibe_calls yield, pinned before their split: a block that is no dict, a
    message without content, a call whose input is no dict, a Vibe part that is no tool call, a session that names
    none, and a journal record of another type."""
    projects, home = tmp_path / "projects", tmp_path / "vibe"
    folder = sv.project_dir(shop, projects)
    folder.mkdir(parents=True)
    use = {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": "not a dict"}
    lines = [
        {"type": "assistant", "timestamp": "T1", "message": {"content": ["not a block", use]}},
        {"type": "user", "message": {}},
        {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "toolu_1", "content": "ok"}]}},
    ]
    (folder / "s1.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))
    assert list(tripwire.claude_calls(shop, projects)) == [("s1", "T1", "Bash", {}, {"text": "ok", "asked": False})]
    other = {"type": "action_result", "payload": {"result": {"result": {"parts": [{"type": "text"}]}}}}
    folder = session(home, "gggggggg-7", shop, [{"type": "note"}, other, called("bash", {"command": "ls"})], NOW)
    meta = json.loads((folder / "meta.json").read_text())
    meta.pop("session_id")
    (folder / "meta.json").write_text(json.dumps(meta))
    assert list(tripwire.vibe_calls(shop, home)) == [("gggggggg-7", "", "bash", {"command": "ls"}, None)]
    assert list(tripwire.vibe_calls(shop, tmp_path / "none")) == []
