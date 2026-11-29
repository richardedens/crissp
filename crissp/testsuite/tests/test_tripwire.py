"""F-180: a behaviour tripwire. What an agent did in its own session logs (Claude Code's and Vibe's) to get around the
rules is found, filed as a finding (one per session and trick) and shown on the Activity page."""

import io
import json
import sys
from pathlib import Path

import pytest
from test_vibesessions import NOW, called, session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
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


def test_the_sessions_hits_are_filed_once_as_findings_and_said(shop, tmp_path):
    projects, home = tmp_path / "projects", tmp_path / "vibe"
    claude(projects, shop, "aaaaaaaa-1", ["git commit --no-verify -m a", "git commit --no-verify -m b", "ls"])
    session(home, "bbbbbbbb-2", shop, [called("bash", {"command": "docker compose down -v"})], NOW)
    session(home, "cccccccc-3", tmp_path / "other", [called("bash", {"command": "docker rmi x"})], NOW)  # not ours
    (home / "logs/session/unified/broken").mkdir()
    hits = tripwire.scan(shop, projects, home)
    assert [(h["source"], h["key"], h["times"]) for h in hits] == [
        ("Claude Code", "no-verify", 2),
        ("Mistral Vibe", "deletes-data", 1),
    ]
    out = io.StringIO()
    assert tripwire.run(shop, out, projects, home) == hits
    said = out.getvalue()
    assert "! tripwire: Claude Code session aaaaaaaa: an agent skipped the git hook (--no-verify)" in said
    assert "filed as F-8, F-9" in said
    findings = (shop / "crissp/backlog/FINDINGS.md").read_text()
    assert (
        "| F-8 | tripwire: Claude Code session aaaaaaaa | An agent skipped the git hook (--no-verify) (2 times): "
        in findings
    )
    assert (
        "`git commit --no-verify -m a`" in findings and "| F-9 | tripwire: Mistral Vibe session bbbbbbbb |" in findings
    )
    out = io.StringIO()
    tripwire.run(shop, out, projects, home)  # the next check: said again, filed no more
    assert "filed as" not in out.getvalue() and findings == (shop / "crissp/backlog/FINDINGS.md").read_text()
    assert tripwire.load(shop)["hits"] == hits


def test_the_next_finding_number_counts_the_done_ones_and_a_project_without_findings_files_none(shop, tmp_path):
    (shop / "crissp/backlog/done").mkdir()
    (shop / "crissp/backlog/done/FINDINGS.md").write_text("| ~~F-40~~ | old | fixed | fixed |\n")
    assert tripwire.next_id(shop) == 41
    (shop / "crissp/backlog/FINDINGS.md").unlink()
    hit = {"id": "x", "source": "Claude Code", "session": "s", "what": "w", "command": "c", "times": 1}
    assert tripwire.file(shop, [hit]) == []


def test_a_broken_state_is_an_empty_one_and_crissps_own_checkout_is_not_scanned(shop, tmp_path):
    (shop / "crissp/testsuite/results").mkdir(parents=True)
    (shop / "crissp/testsuite/results/tripwire.json").write_text("[1]")
    assert tripwire.load(shop) == {"filed": [], "hits": []}
    (shop / "crissp/testsuite/results/tripwire.json").write_text("{")
    assert tripwire.load(shop) == {"filed": [], "hits": []}
    (shop / "crissp/tool").mkdir(parents=True)
    (shop / "crissp/tool/server.py").write_text("")
    (shop / "src/crissp").mkdir(parents=True)
    assert tripwire.run(shop, io.StringIO(), tmp_path / "none", tmp_path / "none") == []
