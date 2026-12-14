"""The crissp MCP server answers from the repository's own files, exactly: the brief, and the backlog by id, status or
what is open; it writes findings, decisions and items in the backlog's own format, under the next free number, and never
accepts work (done is the product owner's). A wrong question gets an answer that says so, never a crash; it speaks MCP
over stdio."""

import io
import json
import re
import runpy
import subprocess
import sys
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[3] / "crissp" / "tool" / "server.py"
spec = __import__("importlib.util").util.spec_from_file_location("crissp_server_under_test", SERVER)
srv = __import__("importlib.util").util.module_from_spec(spec)
spec.loader.exec_module(srv)

EPIC = """# E1 · Quality

### E1-01 · The gate                                   [doing] [M]
Why        a reason
### E1-02 · Frontend tests                             [review] [S]
### E1-03 · Security suite                             [todo]
"""
FINDINGS = """| # | Seen | Observation | Goes to |
|---|---|---|---|
| F-01 | a scan | dumps in an image | E5-01 |
| F-02 | the frontend | only a smoke suite | otherproject |
"""
DECISIONS = """| # | Question | Options | Recommendation |
|---|---|---|---|
| D-04 | Admin kubeconfigs for scans? | a) keep · b) read-only | **b** |
| ~~D-01~~ | A private repository. | 2026-10-23 |
"""


REFACTOR = {t["name"] for t in srv.refactor_tools.tools(srv.refactor_tools.loaded())}  # E11-F10, one module each


def built_in(names: list[str]) -> list[str]:
    """The crissp tool's own tools, without the refactor tools its registry adds as they are built (E11-F10)."""
    return [n for n in names if n not in REFACTOR]


def test_the_refactor_tools_the_registry_loads_are_offered_and_answered():
    assert srv.refactor_tools is not None
    assert not REFACTOR - {t["name"] for t in srv.TOOLS} and not REFACTOR - set(srv.HANDLERS)


def _repo(tmp_path: Path, version: str = "0.1.0\n", cert: str | None = None) -> Path:
    b = tmp_path / "crissp" / "backlog"
    (b / "done").mkdir(parents=True)
    (b / "E1-quality.md").write_text(EPIC)
    (b / "done" / "E0-baseline.md").write_text("### E0-01 · Baseline   [done] [S]\nall there\n")
    (b / "FINDINGS.md").write_text(FINDINGS)
    (b / "done" / "FINDINGS.md").write_text("| F-00 | old | fixed thing | fixed (0.1.0) |\n")
    (b / "DECISIONS.md").write_text(DECISIONS)
    (tmp_path / "VERSION").write_text(version)
    if cert is not None:
        (tmp_path / "crissp" / "testsuite" / "results").mkdir(parents=True)
        (tmp_path / "crissp" / "testsuite" / "results" / "release.json").write_text(cert)
    return tmp_path


def test_the_brief_says_where_the_work_stands(tmp_path):
    text = srv.brief(_repo(tmp_path))
    assert text.splitlines()[:7] == [
        f"{tmp_path.name} 0.1.0 · commit no commits yet · release certificate: none",
        "Doing: E1-01 The gate",
        "In review (waiting for the product owner): E1-02 Frontend tests",
        "Next (first todo): E1-03 Security suite",
        "Open decisions: D-04 Admin kubeconfigs for scans?",
        "Open findings: 2 (the backlog tool with open=findings lists them)",
        "Ask the backlog tool for any F-/D-/E- id instead of reading the backlog files.",
    ]
    assert [line[:6] for line in text.splitlines()[7:]] == [
        "Rule: "
    ] * 5  # F-171 to F-175 and E11-F4-01: the project's rules
    assert "certificate: green full run on abcdef12" in srv.brief(
        _repo(tmp_path / "c", cert='{"commit": "abcdef123456"}')
    )
    assert "certificate: none" in srv.brief(_repo(tmp_path / "d", cert="not json"))
    empty = tmp_path / "e"
    empty.mkdir()
    assert srv.brief(empty).splitlines()[:2] == [
        "e no VERSION · commit no commits yet · release certificate: none",
        "Doing: none",
    ]


def test_the_commit_is_named_once_there_is_one(tmp_path):
    root = _repo(tmp_path)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@t",
            "commit",
            "-q",
            "--allow-empty",
            "-m",
            "x",
        ],
        check=True,
    )
    assert "commit no commits yet" not in srv.brief(root)


def test_the_backlog_answers_exactly_what_is_asked(tmp_path):
    root = _repo(tmp_path)
    assert (
        srv.backlog(root, {"id": "e1-01"})
        == "crissp/backlog/E1-quality.md\n### E1-01 · The gate                                   [doing] [M]\nWhy        a reason"
    )
    assert srv.backlog(root, {"id": "E0-01"}).startswith("crissp/backlog/done/E0-baseline.md\n### E0-01")
    assert (
        srv.backlog(root, {"id": "F-02"})
        == "crissp/backlog/FINDINGS.md\nF-02 | the frontend | only a smoke suite | otherproject"
    )
    assert srv.backlog(root, {"id": "D-01"}).startswith(
        "crissp/backlog/DECISIONS.md (taken)\nD-01 | A private repository."
    )
    assert srv.backlog(root, {"status": "todo"}) == "E1-03 · Security suite [todo] []"
    assert srv.backlog(root, {"status": "parked"}) == "no items parked"
    assert (
        srv.backlog(root, {"open": "findings"})
        == "F-01 → E5-01 · dumps in an image\nF-02 → otherproject · only a smoke suite"
    )
    assert srv.backlog(root, {"open": "decisions"}) == "D-04 Admin kubeconfigs for scans? · recommendation: **b**"
    with pytest.raises(LookupError):
        srv.backlog(root, {"id": "F-99"})
    with pytest.raises(ValueError):
        srv.backlog(root, {})
    bare = tmp_path / "bare"
    bare.mkdir()
    assert srv.backlog(bare, {"open": "findings"}) == "no open findings"
    assert srv.backlog(bare, {"open": "decisions"}) == "no open decisions"


def test_it_speaks_mcp(tmp_path):
    root = _repo(tmp_path)
    init = srv.handle(
        root, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
    )
    assert init["result"]["protocolVersion"] == "2025-03-26" and init["result"]["serverInfo"]["name"] == "crissp"
    assert srv.handle(root, {"id": 2, "method": "initialize"})["result"]["protocolVersion"] == srv.PROTOCOL
    assert srv.handle(root, {"method": "notifications/initialized"}) is None
    listed = [t["name"] for t in srv.handle(root, {"id": 3, "method": "tools/list"})["result"]["tools"]]
    assert built_in(listed) == [
        "brief",
        "stage",
        "backlog",
        "finding",
        "decision",
        "epic",
        "feature",
        "item",
        "amend",
        "complexity",
        "run",
        "status",
        "dashboard",
        "images",
        "standards",
    ]
    assert listed[len(built_in(listed)) :] == sorted(REFACTOR, key=listed.index)  # E11-F10: after the built-in ones
    call = srv.handle(
        root, {"id": 4, "method": "tools/call", "params": {"name": "backlog", "arguments": {"id": "D-04"}}}
    )
    assert "Admin kubeconfigs" in call["result"]["content"][0]["text"] and "isError" not in call["result"]
    assert srv.handle(root, {"id": 5, "method": "tools/call", "params": {"name": "brief"}})["result"]["content"][0][
        "text"
    ]
    wrong = srv.handle(
        root, {"id": 6, "method": "tools/call", "params": {"name": "backlog", "arguments": {"id": "F-99"}}}
    )
    assert wrong["result"] == {"content": [{"type": "text", "text": "F-99 is not in the backlog"}], "isError": True}
    assert srv.handle(root, {"id": 7, "method": "tools/call"})["result"]["isError"]  # no tool named: unknown tool
    assert srv.handle(root, {"id": 8, "method": "ping"})["result"] == {}
    assert srv.handle(root, {"id": 9, "method": "resources/list"})["error"]["code"] == -32601


def test_a_finding_is_written_under_the_next_number(tmp_path):
    root = _repo(tmp_path)
    answer = srv.finding(
        root, {"seen": "deploy.sh (2026-10-23)", "observation": "no\n  lock   file", "goes_to": "E1-01"}
    )
    assert answer == "F-03 written to crissp/backlog/FINDINGS.md"
    lines = (root / "crissp/backlog/FINDINGS.md").read_text().splitlines()
    assert lines[-1] == "| F-03 | deploy.sh (2026-10-23) | no lock file | E1-01 |" and lines[-2].startswith("| F-02 ")
    assert (
        srv.backlog(root, {"id": "F-03"})
        == "crissp/backlog/FINDINGS.md\nF-03 | deploy.sh (2026-10-23) | no lock file | E1-01"
    )
    assert srv.finding(root, {"seen": "a", "observation": "b", "goes_to": "c"}).startswith("F-04 ")
    with pytest.raises(ValueError, match="observation is missing"):
        srv.finding(root, {"seen": "a", "observation": "  ", "goes_to": "c"})
    with pytest.raises(ValueError, match=re.escape("cannot hold a |")):
        srv.finding(root, {"seen": "a", "observation": "x | y", "goes_to": "c"})
    first = tmp_path / "first"
    (first / "crissp/backlog").mkdir(parents=True)
    (first / "crissp/backlog/FINDINGS.md").write_text(
        "# Findings\n\n| # | Seen | Observation | Goes to |\n|---|---|---|---|\n<!-- note -->\n"
    )
    assert (
        srv.finding(first, {"seen": "a", "observation": "b", "goes_to": "c"})
        == "F-01 written to crissp/backlog/FINDINGS.md"
    )
    assert (
        (first / "crissp/backlog/FINDINGS.md")
        .read_text()
        .endswith("|---|---|---|---|\n| F-01 | a | b | c |\n<!-- note -->\n")
    )
    with pytest.raises(LookupError, match=re.escape("FINDINGS.md is missing")):
        srv.finding(tmp_path / "nowhere", {"seen": "a", "observation": "b", "goes_to": "c"})
    (first / "crissp/backlog/FINDINGS.md").write_text("# Findings, no table yet\n")
    with pytest.raises(LookupError, match="no table"):
        srv.finding(first, {"seen": "a", "observation": "b", "goes_to": "c"})


DECISIONS_BOTH = """# Decisions

## Open — need the product owner

| # | Question | Options | Recommendation |
|---|---|---|---|
| D-04 | Admin kubeconfigs? | a) keep · b) read-only | **b** |

## Taken

| # | Decision | Date |
|---|---|---|
| ~~D-01~~ | A private repository. | 2026-10-23 |
"""


def test_a_decision_is_asked_and_then_taken(tmp_path):
    root = _repo(tmp_path)
    path = root / "crissp/backlog/DECISIONS.md"
    path.write_text(DECISIONS_BOTH)
    ask = {"question": "Version scheme?", "options": "a) semver · b) dates", "recommendation": "**a**"}
    assert srv.decision(root, ask) == "D-05 written to crissp/backlog/DECISIONS.md"
    assert (
        "| D-04 | Admin kubeconfigs? | a) keep · b) read-only | **b** |\n"
        "| D-05 | Version scheme? | a) semver · b) dates | **a** |\n\n## Taken" in path.read_text()
    )
    assert (
        srv.decision(root, {"id": "d-04", "decision": "A read-only ServiceAccount.", "date": "2026-10-24"})
        == "D-04 taken, in crissp/backlog/DECISIONS.md"
    )
    text = path.read_text()
    assert "| D-04 |" not in text and text.endswith(
        "| ~~D-01~~ | A private repository. | 2026-10-23 |\n| ~~D-04~~ | A read-only ServiceAccount. | 2026-10-24 |\n"
    )
    assert srv.backlog(root, {"open": "decisions"}).startswith("D-05 Version scheme?")
    assert srv.decision(root, {"id": "D-05", "decision": "Semver."}).startswith("D-05 taken")
    assert f"| ~~D-05~~ | Semver. | {srv.datetime.date.today().isoformat()} |" in path.read_text()
    with pytest.raises(ValueError, match="already taken"):
        srv.decision(root, {"id": "D-01", "decision": "again"})
    with pytest.raises(LookupError, match="D-99 is not in the backlog"):
        srv.decision(root, {"id": "D-99", "decision": "x"})
    with pytest.raises(ValueError, match="not YYYY-MM-DD"):
        srv.decision(root, {"id": "D-04", "decision": "x", "date": "tomorrow"})
    with pytest.raises(ValueError, match="decision is missing"):
        srv.decision(root, {"id": "D-04"})
    with pytest.raises(ValueError, match="question is missing"):
        srv.decision(root, {"options": "a", "recommendation": "b"})
    with pytest.raises(LookupError, match=re.escape("DECISIONS.md is missing")):
        srv.decision(tmp_path / "nowhere", ask)


def test_a_decision_in_a_file_without_sections_still_lands_in_the_right_table(tmp_path):
    root = _repo(tmp_path)  # DECISIONS: one table, open and taken rows together, no headings
    assert srv.decision(root, {"question": "Q?", "options": "a · b", "recommendation": "a"}).startswith("D-05 ")
    assert srv.decision(root, {"id": "D-04", "decision": "b", "date": "2026-10-24"}).startswith("D-04 taken")
    text = (root / "crissp/backlog/DECISIONS.md").read_text()
    assert "| D-05 | Q? | a · b | a |" in text and text.endswith(
        "## Taken\n\n| # | Decision | Date |\n|---|---|---|\n| ~~D-04~~ | b | 2026-10-24 |\n"
    )
    with pytest.raises(LookupError, match="no section"):
        srv.add_row("no heading here\n", "| x |", "## Taken")


def test_an_epic_gets_its_own_file_under_the_next_number(tmp_path):
    root = _repo(tmp_path)
    b = root / "crissp/backlog"
    (b / "README.md").write_text(
        "| File | What |\n|---|---|\n| [E1-quality.md](E1-quality.md) | Quality |\n\n## How an item looks\n"
    )
    answer = srv.epic(root, {"title": "Repair: older C.R.I.S.S.P. projects!", "why": "The layout moved " * 10})
    assert answer == "E2 written to crissp/backlog/E2-repair-older-c-r-i-s-s-p-projects.md, listed in the README"
    text = (b / "E2-repair-older-c-r-i-s-s-p-projects.md").read_text()
    assert (
        text.startswith("# E2 · Repair: older C.R.I.S.S.P. projects!\n\nWhy: The layout moved")
        and max(map(len, text.splitlines())) <= 120
    )
    assert (
        "| [E1-quality.md](E1-quality.md) | Quality |\n"
        "| [E2-repair-older-c-r-i-s-s-p-projects.md](E2-repair-older-c-r-i-s-s-p-projects.md)"
        " | Repair: older C.R.I.S.S.P. projects! |\n\n## How" in (b / "README.md").read_text()
    )
    assert srv.backlog(root, {"id": "e2"}).splitlines()[-2:] == ["Features:", "none yet"]
    (b / "README.md").write_text("no epics listed\n")
    assert (
        srv.epic(root, {"title": "x" * 50, "why": "w"}) == "E3 written to crissp/backlog/E3-epic.md"
    )  # numbers count done/ too
    assert srv.epic(root, {"title": "One two three four five six seven eight nine", "why": "w"}).endswith(
        "E4-one-two-three-four-five-six-seven-eight.md"
    )
    with pytest.raises(ValueError, match="why is missing"):
        srv.epic(root, {"title": "t"})
    with pytest.raises(LookupError, match="backlog is missing"):
        srv.epic(tmp_path / "nowhere", {"title": "t", "why": "w"})


def test_features_and_their_pbis_are_three_levels(tmp_path):
    root = _repo(tmp_path)
    srv.epic(root, {"title": "Repair", "why": "the layout moved"})
    path = root / "crissp/backlog/E2-repair.md"
    assert (
        srv.feature(root, {"epic": "e2", "title": "Detect and plan", "why": "see what would move"})
        == "E2-F1 written to crissp/backlog/E2-repair.md"
    )
    assert srv.feature(root, {"epic": "E2", "title": "Move", "why": "the move itself"}).startswith("E2-F2 ")
    pbi = {
        "feature": "e2-f1",
        "title": "Which layout a project has",
        "size": "s",
        "why": "Nobody sees it " * 12,
        "what": "a check",
        "done_when": "AC-1: it says old",
        "tests": "backend: fixtures",
        "coder": "backend",
        "standards": "—",
    }
    assert srv.item(root, pbi) == "E2-F1-01 written to crissp/backlog/E2-repair.md"
    assert srv.item(root, {**pbi, "title": "The plan", "depends": "E2-F1-01"}).startswith("E2-F1-02 ")
    assert srv.item(root, {**pbi, "feature": "E2-F2", "title": "The move"}).startswith("E2-F2-01 ")
    text = path.read_text()
    order = [m.group(0).split(" · ")[0] for m in re.finditer(r"^#{1,3} E[\w-]+ · ", text, re.MULTILINE)]
    assert order == [
        "# E2",
        "## E2-F1",
        "### E2-F1-01",
        "### E2-F1-02",
        "## E2-F2",
        "### E2-F2-01",
    ]  # each PBI under its feature
    assert f"{'## E2-F1 · Detect and plan':<88} [todo]\nWhy        see what would move\n\n### E2-F1-01" in text
    block = srv.backlog(root, {"id": "E2-F1-01"}).splitlines()
    assert block[1] == f"{'### E2-F1-01 · Which layout a project has':<88} [todo] [S]" and block[1].index("[") == 89
    assert block[2].startswith("Why        Nobody sees it") and len(block[2]) <= 120 and block[3].startswith(" " * 11)
    assert block[block.index("What       a check") :][:5] == [
        "What       a check",
        "Done when  AC-1: it says old",
        "Tests      backend: fixtures",
        "Standards  —",
        "Depends    —",
    ]
    # a PBI ends where the next feature starts
    assert srv.backlog(root, {"id": "E2-F1-02"}).endswith("Depends    E2-F1-01\nCoder      backend\nStage      todo")
    assert srv.backlog(root, {"id": "E2-F1"}).splitlines() == [
        "crissp/backlog/E2-repair.md",
        f"{'## E2-F1 · Detect and plan':<88} [todo]",
        "Why        see what would move",
        "PBIs:",
        "E2-F1-01 · Which layout a project has [todo] [S]",
        "E2-F1-02 · The plan [todo] [S]",
    ]
    assert srv.backlog(root, {"id": "E2"}).splitlines() == [
        "crissp/backlog/E2-repair.md",
        ["# E2 · Repair", "", "Why: the layout moved"][0],
        "",
        "Why: the layout moved",
        "Features:",
        "E2-F1 · Detect and plan [todo]",
        "E2-F2 · Move [todo]",
    ]
    srv.feature(root, {"epic": "E2", "title": "Later", "why": "w"})
    assert srv.backlog(root, {"id": "E2-F3"}).endswith("PBIs:\nnone yet")
    assert srv.backlog(root, {"id": "E1"}).endswith("Features:\nnone yet")  # an epic from before features

    assert (
        srv.item(root, {"id": "e2-f1", "status": "doing"}) == "E2-F1 [todo] → [doing], in crissp/backlog/E2-repair.md"
    )
    assert srv.item(root, {"id": "E2-F1-01", "status": "review"}).startswith("E2-F1-01 [todo] → [review]")
    assert (
        srv.backlog(root, {"status": "doing"})
        == "E2-F1 · Detect and plan [doing] (feature)\nE1-01 · The gate [doing] [M]"
    )
    assert "E2-F1-01 Which layout a project has" in srv.brief(root)  # in review, in the brief
    assert srv.item(root, {"id": "E1-03", "status": "parked"}).startswith(
        "E1-03 [todo] → [parked]"
    )  # items from before features
    with pytest.raises(ValueError, match="a PBI belongs to a feature"):
        srv.item(root, {"epic": "E2", "title": "no feature"})
    with pytest.raises(LookupError, match="E2-F9 is not a feature"):
        srv.item(root, {**pbi, "feature": "E2-F9"})
    with pytest.raises(LookupError, match="E0 is not an open epic"):
        srv.item(root, {**pbi, "feature": "E0-F1"})
    with pytest.raises(ValueError, match="an XL item is split"):
        srv.item(root, {**pbi, "size": "XL"})
    with pytest.raises(ValueError, match=re.escape("done_when: there are no criteria. Number the criteria")):
        srv.item(root, {**pbi, "done_when": ""})
    with pytest.raises(ValueError, match="give the epic"):
        srv.feature(root, {"title": "t", "why": "w"})
    with pytest.raises(LookupError, match="E9 is not an open epic"):
        srv.feature(root, {"epic": "E9", "title": "t", "why": "w"})
    with pytest.raises(ValueError, match="only the product owner accepts"):
        srv.item(root, {"id": "E2-F1", "status": "done"})
    with pytest.raises(ValueError, match="status must be one of todo, doing, review, parked"):
        srv.item(root, {"id": "E2-F1-01"})
    with pytest.raises(LookupError, match="E2-F1-99 is not in the backlog"):
        srv.item(root, {"id": "E2-F1-99", "status": "doing"})
    with pytest.raises(ValueError, match="E0-01 is done"):
        srv.item(root, {"id": "E0-01", "status": "todo"})
    assert srv.until("no newline", 0, srv.HEADING) == "no newline"


def test_the_writers_answer_over_mcp(tmp_path):
    root = _repo(tmp_path)

    def call(name, args):
        return srv.handle(root, {"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})[
            "result"
        ]

    assert (
        call("finding", {"seen": "a", "observation": "b", "goes_to": "c"})["content"][0]["text"]
        == "F-03 written to crissp/backlog/FINDINGS.md"
    )
    assert call("decision", {"question": "q", "options": "o", "recommendation": "r"})["content"][0]["text"].startswith(
        "D-05 "
    )
    assert (
        call("epic", {"title": "Repair", "why": "w"})["content"][0]["text"]
        == "E2 written to crissp/backlog/E2-repair.md"
    )
    assert call("feature", {"epic": "E2", "title": "Plan", "why": "w"})["content"][0]["text"].startswith("E2-F1 ")
    assert call("item", {"id": "E1-03", "status": "parked"})["content"][0]["text"].startswith("E1-03 [todo] → [parked]")
    assert call("item", {"id": "E1-03", "status": "done"})["isError"]
    writers = {t["name"]: t for t in srv.TOOLS if t["name"] in ("finding", "decision", "epic", "feature", "item")}
    assert "Never to done" in writers["item"]["description"] and len(writers) == 5
    assert all("agents never edit the backlog" in t["description"] for t in writers.values())
    assert not list((root / "crissp/backlog").glob("*.tmp"))  # every write lands whole


def test_it_serves_line_by_line_over_stdio(tmp_path):
    root = _repo(tmp_path)
    out = io.StringIO()
    lines = [
        json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}),
        "",
        "not json",
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
    ]
    assert srv.serve(root, io.StringIO("\n".join(lines) + "\n"), out) == 0
    answers = [json.loads(line) for line in out.getvalue().splitlines()]
    assert answers == [
        {"jsonrpc": "2.0", "id": 1, "result": {}},
        {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}},
    ]


def test_it_runs_as_a_script(monkeypatch):
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))
    with pytest.raises(SystemExit) as stop:
        runpy.run_path(str(SERVER), run_name="__main__")
    assert stop.value.code == 0


def test_claude_code_starts_it_from_the_repository_root():
    root = SERVER.parents[2]
    config = json.loads((root / ".mcp.json").read_text())["mcpServers"]["crissp"]
    assert (
        config == {"command": "python3", "args": ["-I", "crissp/tool/server.py"]}
        and (root / config["args"][1]).is_file()
    )
    assert (
        "@crissp/CLAUDE.md" in (root / "CLAUDE.md").read_text()
    )  # the agreement is always loaded, not only on request


def _scripts(root: Path, **bodies: str) -> None:
    """Stand-ins for crissp/<name>.sh: nothing real runs (no tests, no docker, no browser)."""
    for name, body in bodies.items():
        path = root / "crissp" / f"{name}.sh"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)


def _until(predicate, seconds: float = 10.0):
    end = srv.time.monotonic() + seconds
    while srv.time.monotonic() < end:
        if got := predicate():
            return got
        srv.time.sleep(0.05)
    raise AssertionError("waited in vain")


def test_plans_answer_at_once_and_a_deploy_is_never_run(tmp_path, monkeypatch):
    _scripts(tmp_path, check='echo "would run: tools ($1)"', deploy='echo "would rebuild: backend ($1)"; exit 3')
    assert srv.run(tmp_path, {"what": "check-plan"}) == "crissp/check.sh --plan (exit 0)\nwould run: tools (--plan)"
    assert (
        srv.run(tmp_path, {"what": "deploy-plan"})
        == "crissp/deploy.sh --plan (exit 3)\nwould rebuild: backend (--plan)"
    )
    with pytest.raises(ValueError, match="a deploy stays in the product owner's terminal"):
        srv.run(tmp_path, {"what": "deploy"})
    assert "deploy" not in srv.RUNS and all(not a or a in (["--plan"], ["--status"]) for _, a, _ in srv.RUNS.values())
    assert not any("round" in name or "propose" in name for name in srv.RUNS)  # a UX round costs tokens: the owner asks
    monkeypatch.setattr(srv, "ENGINE", tmp_path / "no-engine")  # neither the project nor the engine has it
    with pytest.raises(LookupError, match=re.escape("crissp/check-all.sh is missing")):
        srv.run(tmp_path, {"what": "check-all", "asked": True})
    _scripts(tmp_path, check="sleep 5")
    monkeypatch.setattr(srv, "PLAN_TIMEOUT", 0.2)
    with pytest.raises(ValueError, match=re.escape("took longer than 0.2s")):
        srv.run(tmp_path, {"what": "check-plan"})


def test_a_check_runs_in_the_background_and_status_follows_it(tmp_path):
    _scripts(
        tmp_path,
        check='echo "Backend … passed"; echo "Green: crissp/deploy.sh may go."',
        **{"check-all": 'echo "Coverage gate: RED"; exit 1'},
    )
    assert srv.status(tmp_path) == "Lock: free\nNothing started with run yet."
    started = srv.run(tmp_path, {"what": "check"})
    assert (
        started.startswith("check started: crissp/check.sh (pid ")
        and "log: crissp/testsuite/results/mcp/check.log" in started
    )
    assert "Wait for its result with status (wait: true), not on the pid" in started  # F-31: the pid is no way to wait
    text = _until(lambda: t if "finished" in (t := srv.status(tmp_path)) else None)
    assert (
        "check · started " in text
        and "finished, exit 0 (green)" in text
        and "  Green: crissp/deploy.sh may go." in text
    )
    assert "[crissp] exit" not in text  # the exit marker is read, not shown
    srv.run(tmp_path, {"what": "check-all", "asked": True})
    text = _until(lambda: t if "check-all · " in (t := srv.status(tmp_path)) and "exit 1" in t else None)
    assert (
        "finished, exit 1 · " in text
        and "(green)" not in text.split("check-all · ")[1]
        and "  Coverage gate: RED" in text
    )


def test_one_run_at_a_time_and_a_run_that_died_is_said(tmp_path):
    lock = tmp_path / "crissp/testsuite/results/.run.lock"
    lock.mkdir(parents=True)
    (lock / "pid").write_text(str(srv.os.getpid()))  # this very test holds it: alive
    (lock / "what").write_text("check-all.sh")
    (lock / "since").write_text("14:02")
    _scripts(tmp_path, check="exit 0")
    with pytest.raises(ValueError, match=r"a run is in progress: check-all.sh \(pid \d+, since 14:02\)"):
        srv.run(tmp_path, {"what": "check"})
    assert srv.status(tmp_path).startswith("Lock: check-all.sh (pid ")
    (lock / "pid").write_text("999999999")  # a lock left behind by a run that was killed
    assert srv.held(tmp_path) == "" and srv.alive(999999999) is False
    (lock / "pid").write_text(str(srv.os.getpid()))
    (lock / "what").write_text("")
    (lock / "since").write_text("")
    assert srv.held(tmp_path) == f"a run (pid {srv.os.getpid()}, since ?)"
    (lock / "pid").unlink()
    mcp = tmp_path / "crissp/testsuite/results/mcp"
    mcp.mkdir(parents=True)
    (mcp / "runs.json").write_text(
        json.dumps({"check": {"pid": 999999999, "started": "13:00", "log": "crissp/testsuite/results/mcp/check.log"}})
    )
    (mcp / "check.log").write_text("Backend …\n")
    assert "check · started 13:00 · stopped without an exit code" in srv.status(tmp_path)
    (mcp / "runs.json").write_text(
        json.dumps(
            {"check": {"pid": srv.os.getpid(), "started": "13:00", "log": "crissp/testsuite/results/mcp/check.log"}}
        )
    )
    assert "check · started 13:00 · running" in srv.status(tmp_path)


def _pid(root: Path, key: str) -> int:
    return json.loads((root / "crissp/testsuite/results/mcp/runs.json").read_text())[key]["pid"]


def test_a_finished_check_is_reaped_at_once(tmp_path):
    """F-31: the server waits for every check it started, so a finished one is no zombie that `kill -0 <pid>` still
    finds alive (an agent that waited on the pid hung until its own timeout)."""
    _scripts(tmp_path, check="exit 0")
    srv.run(tmp_path, {"what": "check"})
    pid = _pid(tmp_path, "check")
    _until(lambda: "finished, exit 0" in srv.status(tmp_path))
    assert _until(lambda: not srv.alive(pid), seconds=3)  # unreaped, it stays a zombie: alive for kill -0, forever


def test_status_waits_until_the_run_has_ended(tmp_path, monkeypatch):
    """F-31: status (wait: true) answers once the run has ended, so nobody has to poll or wait on a pid."""
    monkeypatch.setattr(srv, "WAIT_POLL", 0.02)
    _scripts(tmp_path, check='sleep 0.4; echo "Green: crissp/deploy.sh may go."')
    srv.run(tmp_path, {"what": "check"})
    text = srv.status(tmp_path, {"wait": True, "timeout": 10})
    assert (
        "check · started " in text
        and "finished, exit 0 (green)" in text
        and "  Green: crissp/deploy.sh may go." in text
    )
    _scripts(tmp_path, check="sleep 5")
    srv.run(tmp_path, {"what": "check"})
    text = srv.status(tmp_path, {"wait": True, "timeout": 0.2})
    assert (
        text.startswith("Still running after 0.2s; ask status (wait: true) again.\nLock: free")
        and "· running ·" in text
    )
    srv.os.kill(_pid(tmp_path, "check"), 15)
    # the dashboard is served until it is stopped: no run to wait for
    mcp = tmp_path / "crissp/testsuite/results/mcp"
    (mcp / "runs.json").write_text(
        json.dumps(
            {
                "dashboard": {
                    "pid": srv.os.getpid(),
                    "started": "13:00",
                    "log": "crissp/testsuite/results/mcp/dashboard.log",
                }
            }
        )
    )
    (mcp / "dashboard.log").write_text("Dashboard: http://127.0.0.1:8766/dashboard/\n")
    assert srv.running(tmp_path) is False and "dashboard · started 13:00 · running" in srv.status(
        tmp_path, {"wait": True, "timeout": 5}
    )
    # a run from the terminal holds the lock: waited for until it lets go
    lock = tmp_path / "crissp/testsuite/results/.run.lock"
    lock.mkdir()
    (lock / "pid").write_text(str(srv.os.getpid()))
    srv.threading.Timer(0.2, lambda: (lock / "pid").unlink()).start()
    start = srv.time.monotonic()
    assert srv.status(tmp_path, {"wait": True}).startswith("Lock: free") and srv.time.monotonic() - start >= 0.2
    monkeypatch.setattr(srv, "WAIT_MAX", 0.1)  # a timeout above the most is held to it
    (lock / "pid").write_text(str(srv.os.getpid()))
    assert srv.status(tmp_path, {"wait": True, "timeout": 99}).startswith("Still running after 0.1s")
    assert srv.status(tmp_path, {"wait": False, "timeout": 99}).startswith("Lock: ")  # without wait: at once
    for wrong in (
        {"wait": "yes"},
        {"wait": True, "timeout": -1},
        {"wait": True, "timeout": "5"},
        {"wait": True, "timeout": True},
    ):
        with pytest.raises(ValueError):
            srv.status(tmp_path, wrong)
    answer = srv.call(tmp_path, "status", {"wait": "yes"})
    assert answer["isError"] and answer["content"][0]["text"] == "wait is true or false"
    schema = next(t for t in srv.TOOLS if t["name"] == "status")["inputSchema"]["properties"]
    assert schema["wait"]["type"] == "boolean" and schema["timeout"]["type"] == "number"
    assert "not its pid" in next(t for t in srv.TOOLS if t["name"] == "status")["description"]
    assert "never wait on the pid" in next(t for t in srv.TOOLS if t["name"] == "run")["description"]


def _serve(directory: Path):
    """A real local web server on a free port, serving directory (the dashboard's own folder in the real thing)."""
    import functools
    import http.server
    import threading

    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    handler.log_message = lambda *a: None
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd


def _free_port() -> int:
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_served_means_the_dashboard_itself_answers(tmp_path):
    (tmp_path / "dashboard").mkdir()
    (tmp_path / "dashboard" / "index.html").write_text('<a id="sessions"></a>')
    (tmp_path / "other.html").write_text("<p>another program</p>")
    httpd = _serve(tmp_path)
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        assert srv.served(base + "/dashboard/") is True
        assert srv.served(base + "/other.html") is False  # something answers, but not the dashboard
        assert srv.served(base + "/gone/") is False  # a 404: a server from a folder that moved
    finally:
        httpd.shutdown()
    assert srv.served(f"http://127.0.0.1:{_free_port()}/dashboard/") is False  # nothing listens


def test_served_opens_only_this_machines_address(tmp_path):
    """F-91: the address comes from a log line the project's own test.sh writes; served() opened whatever it said, a
    file: URL or another host too. It opens http://127.0.0.1 alone, as the dashboard only listens there."""
    secret = tmp_path / "index.html"
    secret.write_text('<a id="sessions"></a>')
    assert srv.served(secret.as_uri()) is False  # a file, read without a server
    assert srv.served("http://example.invalid/dashboard/") is False
    assert srv.served("http://127.0.0.1.example.invalid:8766/dashboard/") is False  # a host that only starts alike


def test_the_dashboard_is_served_and_its_address_answered(tmp_path, monkeypatch):
    (tmp_path / "web" / "dashboard").mkdir(parents=True)
    (tmp_path / "web" / "dashboard" / "index.html").write_text('<a id="sessions"></a>')
    (tmp_path / "web" / "dashboard" / "stamp").write_text(
        json.dumps({"stamp": 1.0, "root": str(tmp_path.resolve())})
    )  # ours
    httpd = _serve(tmp_path / "web")
    url = f"http://127.0.0.1:{httpd.server_address[1]}/dashboard/"
    try:
        _scripts(tmp_path, test=f'echo "dashboard data: 3 tests"; echo "Dashboard: {url}   (Ctrl-C to stop)"; sleep 30')
        assert (
            srv.dashboard(tmp_path)
            == f"Dashboard: {url} (data rebuilt from the last runs; the open page keeps itself current)"
        )
        pid = json.loads((tmp_path / "crissp/testsuite/results/mcp/runs.json").read_text())["dashboard"]["pid"]
        assert srv.alive(pid)  # it keeps serving after the answer
        srv.os.killpg(pid, 15)
    finally:
        httpd.shutdown()


def test_the_ux_view_is_the_same_server_opened_on_the_ux_suite(tmp_path):
    (tmp_path / "web" / "dashboard").mkdir(parents=True)
    (tmp_path / "web" / "dashboard" / "index.html").write_text('<a id="sessions"></a>')
    (tmp_path / "web" / "dashboard" / "stamp").write_text(
        json.dumps({"stamp": 1.0, "root": str(tmp_path.resolve())})
    )  # ours
    httpd = _serve(tmp_path / "web")
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        _scripts(tmp_path, test=f'[ "$1" = --ux ] || exit 9; echo "Dashboard: {base}/ux/"; sleep 30')
        assert (
            srv.dashboard(tmp_path, {"view": "ux"})
            == f"Dashboard: {base}/ux/ (data rebuilt from the last runs; the open page keeps itself current)"
        )
        srv.os.killpg(
            json.loads((tmp_path / "crissp/testsuite/results/mcp/runs.json").read_text())["dashboard"]["pid"], 15
        )
    finally:
        httpd.shutdown()
    with pytest.raises(ValueError, match="view must be one of tests, ux"):
        srv.dashboard(tmp_path, {"view": "deploy"})


def test_ux_status_answers_at_once_what_the_ux_team_does(tmp_path):
    _scripts(tmp_path, ux='[ "$1" = --status ] && echo "The team is free (up to 3 at once). 0 round(s), 0 design(s)."')
    assert (
        srv.run(tmp_path, {"what": "ux-status"})
        == "crissp/ux.sh --status (exit 0)\nThe team is free (up to 3 at once). 0 round(s), 0 design(s)."
    )


def test_it_works_for_the_project_it_is_started_in():
    """CRISSP_ROOT, or the current directory (Claude Code starts it in the project's root): never its own place."""
    assert Path(srv.os.environ.get("CRISSP_ROOT") or srv.os.getcwd()).resolve() == srv.ROOT


def test_a_dashboard_that_says_its_address_but_does_not_serve_is_reported(tmp_path, monkeypatch):
    # what happened on 2026-10-23: test.sh says "Dashboard: …" before it starts the server, the port was held by an old
    # server from a moved folder (404s), the new server failed: the tool must not answer the address as if it worked
    url = f"http://127.0.0.1:{_free_port()}/dashboard/"
    _scripts(
        tmp_path, test=f'echo "Dashboard: {url}   (Ctrl-C to stop)"; echo "OSError: Address already in use" >&2; exit 1'
    )
    with pytest.raises(
        ValueError, match=r"the dashboard did not start:\nDashboard: .*\nOSError: Address already in use"
    ):
        srv.dashboard(tmp_path)
    _scripts(tmp_path, test='echo "usage: crissp/test.sh --dashboard" >&2; exit 2')
    with pytest.raises(ValueError, match=re.escape("the dashboard did not start:\nusage: crissp/test.sh --dashboard")):
        srv.dashboard(tmp_path)
    _scripts(tmp_path, test="sleep 5")
    monkeypatch.setattr(srv, "DASHBOARD_WAIT", 0.3)
    with pytest.raises(
        ValueError, match=re.escape("said nothing in 0.3s; it may still be starting: call dashboard again")
    ):
        srv.dashboard(tmp_path)
    monkeypatch.setattr(srv, "ENGINE", tmp_path / "no-engine")
    with pytest.raises(LookupError, match=re.escape("crissp/test.sh is missing")):
        srv.dashboard(tmp_path / "nowhere")


def test_served_is_only_this_projects_dashboard(tmp_path):
    """F-09: the address answers with a dashboard, and its stamp names this project; another project's is not ours."""
    import http.server
    import threading

    def stamp(root):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = (
                    b'<a id="sessions"></a>'
                    if not self.path.endswith("stamp")
                    else json.dumps({"stamp": 1.0, "root": root}).encode()
                )
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        return httpd, f"http://127.0.0.1:{httpd.server_address[1]}/dashboard/"

    ours, url = stamp(str(tmp_path.resolve()))
    other, other_url = stamp("/elsewhere/shop")
    try:
        assert srv.served(url, tmp_path) is True and srv.served(other_url, tmp_path) is False
        assert srv.served(other_url) is True  # without a project to compare: any dashboard
    finally:
        ours.shutdown()
        other.shutdown()


def test_test_sh_takes_the_next_port_when_another_projects_dashboard_holds_it(tmp_path):
    """F-09: crissp dashboard in a second project never opens the first project's dashboard."""
    import http.server
    import shutil
    import subprocess
    import threading

    root = tmp_path / "repo"
    (root / "crissp/testsuite/lib").mkdir(parents=True)
    shutil.copy(SERVER.parents[1] / "test.sh", root / "crissp" / "test.sh")
    for name in ("place.py", "project.py", "limits.py"):  # the real port choice
        shutil.copy(SERVER.parents[1] / "testsuite" / "lib" / name, root / "crissp/testsuite/lib" / name)
    shutil.copytree(SERVER.parents[1] / "standards", root / "crissp/standards")  # E12-F1-04: the limits' source
    for name in ("measure.py", "collect.py"):  # stand-ins: no sessions, no results to read
        (root / "crissp/testsuite/lib" / name).write_text("")
    (root / "crissp/testsuite/lib/serve.py").write_text(
        "import sys\nprint('serve', *sys.argv[1:])\n"
    )  # never a real server

    class Other(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"stamp": 1.0, "root": "/elsewhere/shop"}).encode())

        def log_message(self, *a):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Other)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    port = httpd.server_address[1]
    try:
        done = subprocess.run(
            [str(root / "crissp" / "test.sh"), "--dashboard"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            env={
                **{k: v for k, v in srv.os.environ.items() if k != "CRISSP_ROOT"},
                "CRISSP_DASHBOARD_PORT": str(port),
                "CRISSP_NO_BROWSER": "1",
            },
        )
    finally:
        httpd.shutdown()
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"Port {port} serves the dashboard of /elsewhere/shop: this project gets port" in done.stdout
    served_on = int(done.stdout.split("serve --port ")[1].split()[0])
    assert served_on != port and f"Dashboard: http://127.0.0.1:{served_on}/dashboard/" in done.stdout


def test_test_sh_names_a_port_held_by_something_else(tmp_path):
    import shutil
    import socket
    import subprocess

    root = tmp_path / "repo"
    (root / "crissp/testsuite/lib").mkdir(parents=True)
    shutil.copy(SERVER.parents[1] / "test.sh", root / "crissp" / "test.sh")
    for name in ("place.py", "project.py", "limits.py"):  # the real port choice
        shutil.copy(SERVER.parents[1] / "testsuite" / "lib" / name, root / "crissp/testsuite/lib" / name)
    shutil.copytree(SERVER.parents[1] / "standards", root / "crissp/standards")  # E12-F1-04: the limits' source
    for name in ("measure.py", "collect.py"):  # stand-ins: no sessions, no results to read
        (root / "crissp/testsuite/lib" / name).write_text("")
    with socket.socket() as held:
        held.bind(("127.0.0.1", 0))
        held.listen()
        port = held.getsockname()[1]
        done = subprocess.run(
            [str(root / "crissp" / "test.sh"), "--dashboard"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
            env={**srv.os.environ, "CRISSP_DASHBOARD_PORT": str(port)},
        )
    assert (
        done.returncode == 1
        and f"Port {port} is in use" in done.stderr
        and "does not serve this dashboard" in done.stderr
    )
    assert "Dashboard:" not in done.stdout  # it no longer claims an address it cannot serve


def test_run_status_and_dashboard_answer_over_mcp(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "ENGINE", tmp_path / "no-engine")  # never the real dashboard from a test
    _scripts(tmp_path, check='echo "plan"')

    def call(name, args=None):
        request = {"id": 1, "method": "tools/call", "params": {"name": name, "arguments": args or {}}}
        return srv.handle(tmp_path, request)["result"]

    assert call("run", {"what": "check-plan"})["content"][0]["text"].endswith("plan")
    assert call("status")["content"][0]["text"].startswith("Lock: free")
    assert call("dashboard")["isError"]  # no crissp/test.sh here
    assert built_in([t["name"] for t in srv.TOOLS])[-5:] == ["run", "status", "dashboard", "images", "standards"]


def test_an_installed_project_runs_the_engines_own_scripts(tmp_path, monkeypatch):
    """A project made with `crissp init` has no crissp/check.sh of its own: the tool runs the engine's, for the project."""
    engine = tmp_path / "engine"
    engine.mkdir()
    (engine / "check.sh").write_text('#!/usr/bin/env bash\necho "engine plan for $CRISSP_ROOT"\n')
    (engine / "check.sh").chmod(0o755)
    project = tmp_path / "project"
    (project / "crissp").mkdir(parents=True)
    monkeypatch.setattr(srv, "ENGINE", engine)
    assert srv.script(project, "check.sh") == engine / "check.sh"
    (project / "crissp" / "check.sh").write_text("echo own\n")
    assert srv.script(project, "check.sh") == project / "crissp" / "check.sh"  # a project's own script wins


def test_every_answer_fits_a_tool_call_budget_of_a_minute():
    """F-108: Vibe cancels a tool call after 60 s, and the next call waits behind it (the server answers one at a time):
    the dashboard's wait, a plan's and status's default wait all stay under that."""
    assert max(srv.DASHBOARD_WAIT, srv.PLAN_TIMEOUT, srv.WAIT) < 60


def test_a_dashboard_this_project_already_serves_is_answered_without_a_restart(tmp_path):
    """F-108: a second dashboard call started test.sh again over the running server and rewrote the log it writes
    into (status then showed NUL bytes); a dashboard the log names and that serves this project is answered at once."""
    (tmp_path / "web" / "dashboard").mkdir(parents=True)
    (tmp_path / "web" / "dashboard" / "index.html").write_text('<a id="sessions"></a>')
    (tmp_path / "web" / "dashboard" / "stamp").write_text(json.dumps({"stamp": 1.0, "root": str(tmp_path.resolve())}))
    httpd = _serve(tmp_path / "web")
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    log = tmp_path / "crissp/testsuite/results/mcp/dashboard.log"
    log.parent.mkdir(parents=True)
    log.write_text(f"dashboard data: 3 tests\nDashboard: {base}/dashboard/   (Ctrl-C to stop)\n")
    _scripts(tmp_path, test="echo started again; exit 9")
    try:
        assert srv.dashboard(tmp_path, {"view": "ux"}).startswith(f"Dashboard: {base}/ux/ ")
        assert srv.dashboard(tmp_path).startswith(f"Dashboard: {base}/dashboard/ ")
        assert "started again" not in log.read_text() and not (log.parent / "runs.json").exists()
    finally:
        httpd.shutdown()


def test_the_full_run_starts_only_when_the_product_owner_asked_for_it(tmp_path):
    """F-112: a Vibe session took "use crissp to the fullest" as a yes and started check-all. The tool starts the full
    run only with asked: true, said by an agent the product owner asked for that run; else it says what to do."""
    _scripts(tmp_path, **{"check-all": "echo full run"})
    for args in ({"what": "check-all"}, {"what": "check-all", "asked": False}, {"what": "check-all", "asked": "yes"}):
        with pytest.raises(
            ValueError, match="the product owner's to start: ask them; once they asked for the full run"
        ):
            srv.run(tmp_path, args)
    assert not (tmp_path / "crissp/testsuite/results/mcp/runs.json").exists()
    schema = next(t for t in srv.TOOLS if t["name"] == "run")["inputSchema"]["properties"]
    assert schema["asked"]["type"] == "boolean" and "product owner" in schema["asked"]["description"]


def test_stage_says_where_the_work_is_in_the_six_stages_and_how_to_help(tmp_path):
    """F-130: the stage tool answers from lib/stages.py, the same as the Stages page: where the work is now, every stage
    in a few lines, and for one stage what Claude or Vibe does to help with it."""
    root = _repo(tmp_path)

    def call(args):
        return srv.handle(root, {"id": 1, "method": "tools/call", "params": {"name": "stage", "arguments": args}})[
            "result"
        ]

    whole = call({})["content"][0]["text"]
    assert whole.startswith("The work is in Build: E1-01 is being built.")
    assert "  Discover · setup: No UX suite yet" in whole
    one = call({"stage": "discover"})["content"][0]["text"]
    assert one.startswith("Discover · setup") and "crissp/uxsuite/team.json" in one and "crissp ux --map" in one
    assert call({"stage": "deploy"})["isError"]
    schema = next(t for t in srv.TOOLS if t["name"] == "stage")["inputSchema"]["properties"]["stage"]
    assert schema["enum"] == ["discover", "plan", "build", "verify", "review", "release"]
    init = srv.handle(root, {"id": 2, "method": "initialize"})["result"]["instructions"]
    assert "call stage" in init and "<!-- CRISSP" in init
    assert "readable code" in init  # E11-F4-01: the limits come with every brief


def test_stage_comes_from_the_project_s_engine_or_this_one(tmp_path, monkeypatch):
    root = _repo(tmp_path)
    monkeypatch.setattr(srv, "ENGINE", tmp_path / "no-engine")
    assert srv.call(root, "stage", {})["isError"]  # neither the project nor the engine has lib/stages.py
    lib = root / "crissp" / "testsuite" / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    (lib / "stages.py").write_text(
        "def state(root, crissp):\n    return {}\n\ndef text(state, key=None):\n    return 'own'\n"
    )
    assert srv.call(root, "stage", {})["content"][0]["text"] == "own"


def test_an_upgrade_after_the_session_started_is_said_on_every_call(tmp_path, monkeypatch):
    """F-170: Claude Code and Vibe start the crissp tools once per session; after `uvx crissp@latest repair --yes`
    moved the pin they quietly kept running the older crissp. Now every call says to restart, and runs nothing."""
    root = _repo(tmp_path)
    (root / ".mcp.json").write_text(json.dumps({"mcpServers": {"crissp": {"args": ["crissp==0.2.3", "mcp"]}}}))
    monkeypatch.setattr(srv, "RUNNING", "0.2.2")
    answer = srv.call(root, "brief", {})
    assert answer["isError"] and answer["content"][0]["text"].startswith("crissp was upgraded to 0.2.3")
    assert "/mcp" in answer["content"][0]["text"]
    monkeypatch.setattr(srv, "RUNNING", "0.2.3")
    assert "isError" not in srv.call(root, "brief", {})
    init = srv.handle(root, {"id": 1, "method": "initialize"})
    assert init["result"]["serverInfo"]["version"] == "0.2.3"  # F-170: was always 0.1.0


def test_the_checkout_names_its_own_version(monkeypatch):
    monkeypatch.setattr(srv, "RUNNING", None)
    assert srv.version() == (SERVER.parents[2] / "VERSION").read_text().strip()
    monkeypatch.setattr(srv, "ENGINE", Path("/nowhere/crissp"))
    assert srv.version() == "unknown"
    assert srv.engine_module("pin") is None  # an engine without lib/pin.py: the tools still answer
    monkeypatch.setattr(srv, "pin", None)
    assert srv.call(Path("/nowhere"), "nothing", {})["content"][0]["text"] == "unknown tool nothing"


def test_the_images_tool_says_which_image_to_use_and_whether_dhi_answers(tmp_path, monkeypatch):
    """F-172: every image the project names, against its policy; dhi.io first when it answers here."""
    suites = tmp_path / "crissp/testsuite/suites.json"
    suites.parent.mkdir(parents=True)
    suites.write_text(json.dumps({"product": "x", "audit": {"dockerfiles": ["Dockerfile"], "image_policy": {}}}))
    (tmp_path / "Dockerfile").write_text("FROM python:3.15-slim\n")
    text = srv.images(tmp_path, {}, reachable=lambda: True)
    first, second = text.splitlines()
    assert first.startswith("Registries, in order: dhi.io, docker.io/library") and first.endswith(
        "dhi.io answers here."
    )
    assert "python:3.15-slim" in second and "keeps the policy" not in second
    assert "!! dhi.io does not answer here" in srv.images(tmp_path, {}, reachable=lambda: False)
    pinned = "docker.io/library/python:3.15-slim@sha256:" + "a" * 64
    assert srv.images(tmp_path, {"image": pinned}, reachable=lambda: False).splitlines()[1] == (
        f"image {pinned}: keeps the policy"
    )
    suites.write_text(json.dumps({"product": "x", "audit": {"image_policy": {"registries": ["ghcr.io/me"]}}}))
    assert srv.images(tmp_path, {}).splitlines() == [
        "Registries, in order: ghcr.io/me; every image pinned by digest.",
        "No images named yet (Dockerfiles, docker-compose.yml, the chart's values).",
    ]
    monkeypatch.setattr(srv, "guard_policy", None)
    answer = srv.call(tmp_path, "images", {})
    assert answer["isError"] and "no image policy" in answer["content"][0]["text"]


def test_the_backlog_files_are_read_and_written_by_their_own_module_the_tool_answers_with(tmp_path):
    """covers: E11-F11-07/AC-5 (its item part). The backlog's readers and writers live in
    crissp/tool/backlog_files.py (server.py stays under the long-file limit); the tool answers with them, and the UX
    suite, the board and the stages still find them on the tool."""
    path = SERVER.parent / "backlog_files.py"
    spec = __import__("importlib.util").util.spec_from_file_location("backlog_files_under_test", path)
    files = __import__("importlib.util").util.module_from_spec(spec)
    spec.loader.exec_module(files)
    root = _repo(tmp_path)
    said = files.epic(root, {"title": "Readable code", "why": "knots"})
    assert said == "E2 written to crissp/backlog/E2-readable-code.md"
    assert files.feature(root, {"epic": "E2", "title": "lib", "why": "w"}).startswith("E2-F1 written")
    said = files.item(
        root,
        {"feature": "E2-F1", "title": "t", "size": "S", "why": "w", "what": "x", "done_when": "AC-1: d", "tests": "t"}
        | {"standards": "—", "coder": "backend"},
    )
    assert said.startswith("E2-F1-01 written") and "E2-F1-01" in [i["id"] for i in srv.items(root)]
    for name in ("items", "features", "epic_files", "open_epic", "backlog_dir", "EPIC", "ITEM", "read"):
        assert getattr(srv, name) is getattr(srv.backlog_files, name), name  # the tool answers with them
    assert not hasattr(srv, "no_such_name")  # a name neither the tool nor the backlog's files has
    _item_writes_through_backlog_files(tmp_path)  # item: the tool's own, held (F-227), writing through backlog_files


def _item_writes_through_backlog_files(tmp_path: Path) -> None:
    """The tool's item writes exactly what backlog_files.item writes, a new PBI and a move, and refuses a move to
    review while an amendment waits (E11-F11-07/AC-5, F-227)."""
    by_tool, by_files = _shop(tmp_path / "tool"), _shop(tmp_path / "files")
    pbi = {"feature": "E2-F1", "title": "t", "size": "S", "why": "w", "what": "x", "tests": "t", "coder": "both"}
    for args in (pbi | {"standards": "—", "done_when": "AC-1: d"}, {"id": "E2-F1-02", "status": "doing"}):
        assert srv.item(by_tool, args) == srv.backlog_files.item(by_files, args)
    shop = "crissp/backlog/E2-shop.md"
    assert (by_tool / shop).read_bytes() == (by_files / shop).read_bytes()
    assert "isError" not in _amend(by_tool, id="E2-F1-01", done_when=PROPOSED, why="ten is enough")
    before = (by_tool / shop).read_bytes()
    with pytest.raises(ValueError, match="crissp approve amendment E2-F1-01"):
        srv.item(by_tool, {"id": "E2-F1-01", "status": "review"})
    assert (by_tool / shop).read_bytes() == before


def test_complexity_proposes_the_rewrite_and_writes_it_only_when_asked(tmp_path, monkeypatch):
    """E11-F6-01: the crissp tool complexity (lib/rewrite.py) shows the proposal; write: true writes it through the
    backlog's own writers; a wrong write is an answer that says so; an engine without it says that."""
    root = _repo(tmp_path)
    results = root / "crissp/testsuite/results"
    results.mkdir(parents=True)
    knot = {"file": "app/backend/orders.py", "function": "price", "line": 3, "ccn": 61}
    (results / "quality.json").write_text(json.dumps({"complex": [knot], "cognitive": []}))
    (results / "architecture.json").write_text(json.dumps({"backend": {}}))
    (root / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": []}))
    assert "complexity" in [t["name"] for t in srv.TOOLS]
    shown = srv.call(root, "complexity", {})["content"][0]["text"]
    assert "1 function at 50 or more" in shown and "orders.py::price from 61 to under 10" in shown
    assert not list((root / "crissp/backlog").glob("E2-*.md"))
    said = srv.call(root, "complexity", {"write": True})["content"][0]["text"]
    assert "E2-F1-01 written" in said and "E2-F1-01" in srv.backlog(root, {"status": "todo"})
    assert srv.call(root, "complexity", {"write": "yes"})["isError"]
    monkeypatch.setattr(srv, "rewrite", None)
    answer = srv.call(root, "complexity", {})
    assert answer["isError"] and "lib/rewrite.py" in answer["content"][0]["text"]


# --- E12-F1-02 (D-08): each item names its standards, and the tool answers exactly those rules ---

STANDARD = """# 07 — Multi-tenancy

- **[MT-DB-001] MUST** Every tenant-owned table has `tenant_id NOT NULL`.
- **[MT-DB-002] MUST NOT** connect as the table owner.
"""


def test_a_pbi_names_the_standards_that_apply_and_only_existing_ones(tmp_path):
    root = _repo(tmp_path)
    (root / "crissp/standards").mkdir(parents=True)
    (root / "crissp/standards/07-multi-tenancy.md").write_text(STANDARD)
    srv.epic(root, {"title": "Shop", "why": "sell"})
    srv.feature(root, {"epic": "E2", "title": "Orders", "why": "orders"})
    pbi = {"feature": "E2-F1", "title": "Invoices", "size": "S", "why": "w", "what": "x", "done_when": "AC-1: y"}
    pbi |= {"tests": "test_invoices.py", "coder": "backend"}
    said = srv.call(root, "item", pbi)
    assert said["isError"] and said["content"][0]["text"] == "standards is missing"
    said = srv.call(root, "item", {**pbi, "standards": "MT-DB-*, MT-XX-9, 05"})
    assert said["isError"] and "not in the standard: MT-XX-9, 05" in said["content"][0]["text"]
    said = srv.call(root, "item", {**pbi, "standards": "MT-DB-*"})
    assert said["content"][0]["text"].startswith("E2-F1-01 written")
    assert "Standards  MT-DB-*" in srv.backlog(root, {"id": "E2-F1-01"})
    said = srv.call(root, "standards", {"item": "e2-f1-01"})["content"][0]["text"]
    assert said.startswith("E2-F1-01: 2 rules of the standard") and "[MT-DB-002] MUST NOT" in said
    said = srv.call(root, "standards", {"refs": "MT-DB-001, XX-1"})["content"][0]["text"]
    assert "[MT-DB-001]" in said and "MT-DB-002" not in said and "Not in the standard: XX-1." in said
    assert srv.call(root, "standards", {})["isError"]
    assert srv.item(root, {"id": "E2-F1-01", "status": "doing"}).startswith("E2-F1-01 [todo] → [doing]")


def test_without_the_engines_standards_module_the_tool_says_so(tmp_path, monkeypatch):
    monkeypatch.setattr(srv, "standards_lib", None)
    said = srv.call(_repo(tmp_path), "standards", {"refs": "MT-DB-001"})
    assert said["isError"] and "lib/standards.py is missing" in said["content"][0]["text"]


SHOP = Path(__file__).resolve().parent / "fixtures" / "E2-shop-amend.md"  # E11-F11-07: a fixture epic to amend
WAS, PROPOSED = "AC-1: the list shows every order.", "AC-1: the list shows the last ten orders."


def _shop(tmp_path: Path) -> Path:
    root = _repo(tmp_path)
    (root / "crissp/backlog/E2-shop.md").write_bytes(SHOP.read_bytes())
    return root


def _amend(root: Path, **args) -> dict:
    return srv.handle(root, {"id": 1, "method": "tools/call", "params": {"name": "amend", "arguments": args}})["result"]


def test_amend_proposes_and_answers_with_the_command_for_the_product_owner(tmp_path):
    """covers: E11-F11-07/AC-1"""
    root = _shop(tmp_path)
    said = _amend(root, id="E2-F1-01", done_when=PROPOSED, why="ten is enough")
    assert "isError" not in said and "crissp approve amendment E2-F1-01" in said["content"][0]["text"]
    pbi = srv.backlog(root, {"id": "E2-F1-01"})
    assert f"Done when  {WAS}" in pbi and PROPOSED in " ".join(pbi.split())  # the PBI as it was, the proposal below
    assert _amend(root, id="E2-F1-99", title="x", why="w")["isError"]
    assert _amend(root, id="E2-F1-01", title="x", why="")["isError"]


def test_the_amend_tool_takes_the_fields_a_pbi_has_and_why():
    """covers: E11-F11-07/AC-1"""
    offered = [t for t in srv.TOOLS if t["name"] == "amend"]
    assert len(offered) == 1
    tool = offered[0]
    schema = tool["inputSchema"]
    assert set(schema["properties"]) >= {"id", "why", "title", "what", "done_when", "tests", "standards", "size"}
    assert set(schema["required"]) == {"id", "why"} and schema["additionalProperties"] is False
    assert "crissp approve amendment" in tool["description"]


def test_no_tool_call_applies_an_amendment(tmp_path):
    """covers: E11-F11-07/AC-6"""
    root = _shop(tmp_path)
    assert "isError" not in _amend(root, id="E2-F1-01", done_when=PROPOSED, why="ten is enough")
    for args in ({"approve": True}, {"yes": "approve"}, {"said": "Owner"}, {"apply": True}):
        _amend(root, id="E2-F1-01", done_when=PROPOSED, why="ten is enough", **args)
    assert srv.call(root, "item", {"id": "E2-F1-01", "status": "review", "approve": True}).get("isError")
    pbi = srv.backlog(root, {"id": "E2-F1-01"})
    assert f"Done when  {WAS}" in pbi and "[doing]" in pbi.splitlines()[1]


def test_item_refuses_review_while_an_amendment_waits_and_names_the_command(tmp_path, monkeypatch):
    """covers: E11-F11-07/AC-5"""
    root = _shop(tmp_path)
    assert "isError" not in _amend(root, id="E2-F1-01", done_when=PROPOSED, why="ten is enough")
    said = srv.call(root, "item", {"id": "E2-F1-01", "status": "review"})
    assert said.get("isError") and "crissp approve amendment E2-F1-01" in said["content"][0]["text"]
    assert "[doing]" in srv.backlog(root, {"id": "E2-F1-01"}).splitlines()[1]
    assert srv.item(root, {"id": "E2-F1-02", "status": "review"}).startswith("E2-F1-02 [todo] → [review]")
    sys.path.insert(0, str(SERVER.parents[1] / "testsuite" / "lib"))
    import approval_route
    import approve_amendment

    monkeypatch.setattr(approve_amendment.asked, "heard", lambda *a, **k: None)
    yes = approval_route.Yes(ask=lambda q: True)
    assert approve_amendment.approve(root, ["E2-F1-01"], yes, out=io.StringIO()) == 0
    assert srv.item(root, {"id": "E2-F1-01", "status": "review"}).startswith("E2-F1-01 [doing] → [review]")


def test_a_move_to_review_through_the_loaded_tools_item_is_held_too(tmp_path):
    """covers: E11-F11-07/AC-5 (F-227: the UX suite's accept loads the tool as ux_backlog.tool does and calls its
    item)"""
    root = _shop(tmp_path)
    assert "isError" not in _amend(root, id="E2-F1-01", done_when=PROPOSED, why="ten is enough")
    loaded = __import__("importlib.util").util.spec_from_file_location("crissp_tool_for_the_uxsuite", SERVER)
    crissp = __import__("importlib.util").util.module_from_spec(loaded)
    loaded.loader.exec_module(crissp)
    before = (root / "crissp/backlog/E2-shop.md").read_bytes()
    with pytest.raises(ValueError, match="crissp approve amendment E2-F1-01"):
        crissp.item(root, {"id": "E2-F1-01", "status": "review"})
    assert (root / "crissp/backlog/E2-shop.md").read_bytes() == before
