"""The gates are the product owner's (lib/gatekeep.py, F-176): a commit that loosens a lint, test or scan setting, or
adds a suppression comment, stops until the product owner approves that very content (in the agent's own question, or
at a terminal); a baseline may always get stricter. Cases from a real Vibe run: an S101 ignore for the tests, a .venv
coverage omit, 45 accepted risks."""

import ast
import base64
import datetime
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approvals_file
import approve_amendment
import approve_routes
import approve_tests
import gatekeep
import limits
import quality
import signed


@pytest.fixture(autouse=True)
def no_session_logs(monkeypatch):
    """Never the developer's own Claude Code or Vibe logs: no answer there unless a test gives one."""
    monkeypatch.setattr(gatekeep.asked, "answered", lambda *a, **k: None)


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True, text=True).stdout


def repo(tmp_path: Path) -> Path:
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "user.name", "Owner")
    git(tmp_path, "config", "user.email", "owner@example.org")
    return tmp_path


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def commit(root: Path, message: str = "x") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", message)


def test_which_files_drive_a_gate():
    assert gatekeep.gate_of("app/backend/pyproject.toml") == "ruff, pytest and coverage settings"
    assert gatekeep.gate_of("pyproject.toml") == "ruff, pytest and coverage settings"
    assert gatekeep.gate_of("app/frontend/eslint.config.mjs") == "the JavaScript lint (ESLint)"
    assert gatekeep.gate_of(".github/workflows/ci.yml") == "the CI"
    assert gatekeep.gate_of("crissp/testsuite/accepted-risks.json") == "the CVE audit (accepted risks)"
    assert gatekeep.gate_of("crissp/testsuite/quality-baseline.json") == "a baseline (it may only get stricter)"
    assert gatekeep.gate_of("app/backend/main.py") is None


def test_a_loosened_lint_setting_stops_until_the_product_owner_approves_it(tmp_path):
    root = repo(tmp_path)
    write(root / "app/backend/pyproject.toml", '[tool.ruff.lint]\nselect = ["S"]\n')
    write(root / "app/backend/main.py", "print(1)\n")
    commit(root)
    write(
        root / "app/backend/pyproject.toml",
        '[tool.ruff.lint]\nselect = ["S"]\nper-file-ignores = {"tests/*" = ["S101"]}\n',
    )
    git(root, "add", "-A")
    said = gatekeep.check(root, gatekeep.staged(root))
    assert said[0] == "app/backend/pyproject.toml changed (ruff, pytest and coverage settings)"
    assert "An agent: undo it" in said[-1] and "crissp approve app/backend/pyproject.toml --why" in said[-1]
    assert (
        gatekeep.approve(
            root,
            ["app/backend/pyproject.toml"],
            "tests may assert",
            yes=gatekeep.Yes(ask=lambda q: True),
            out=io.StringIO(),
        )
        == 0
    )
    assert gatekeep.check(root, gatekeep.staged(root)) == []  # approved: this content
    write(root / "app/backend/pyproject.toml", "[tool.ruff.lint]\nselect = []\n")
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root))[0].startswith(
        "app/backend/pyproject.toml changed"
    )  # not this one


def test_a_new_suppression_comment_stops_in_any_file(tmp_path):
    root = repo(tmp_path)
    write(root / "app/backend/main.py", "import os  # noqa: F401\n")
    commit(root)
    write(root / "app/backend/main.py", "import os  # noqa: F401\nx = eval(y)  # nosec\nz = 1  # pragma: no cover\n")
    write(root / "app/frontend/a.ts", "// @ts-ignore\nlet x = 1; // eslint-disable-line\n")
    write(root / "app/backend/other.py", "y = 2\n")
    git(root, "add", "-A")
    said = gatekeep.check(root, gatekeep.staged(root))
    assert said[:2] == [
        "app/backend/main.py changed, new suppressions: # nosec, pragma: no cover",
        "app/frontend/a.ts changed, new suppressions: @ts-ignore, eslint-disable",
    ]
    assert len(said) == 3  # the plain new file passes


def test_the_complexity_measures_cannot_be_silenced_either():  # E11-F3-01
    assert gatekeep.added_suppressions(b"", b"def knot(a):  # lizard forgives\n") == ["lizard forgives"]
    assert gatekeep.added_suppressions(b"", b"#lizard forgive global\n") == ["lizard forgive"]
    assert gatekeep.added_suppressions(b"", b'/* eslint complexity: ["error", 99] */\n') == ["/* eslint complexity:"]
    assert gatekeep.added_suppressions(b"", b"/*eslint sonarjs/cognitive-complexity: off*/\n") == [
        "/*eslint sonarjs/cognitive-complexity:"
    ]
    assert gatekeep.added_suppressions(b"", b"/* eslint-env browser */\n/* global x */\n") == []  # no rule loosened


def test_prose_that_names_a_suppression_is_no_suppression(tmp_path):
    """F-198: a project that decided "no nosemgrep, no noqa, ever" and wrote it in its backlog needed an approval of
    every later edit of FINDINGS.md. Only code and configuration suppress a scan; Markdown and text documents, and the
    backlog, never do, nor drive a gate. Code stays strict."""
    root = repo(tmp_path)
    decided = "We decided: never `# nosemgrep`, never `# noqa`, no `eslint-disable`.\n"
    write(root / "crissp/backlog/FINDINGS.md", "# Findings\n")
    write(root / "README.md", "# App\n")
    commit(root)
    write(root / "crissp/backlog/FINDINGS.md", "# Findings\n" + decided)
    write(root / "crissp/backlog/DECISIONS.md", decided)
    write(root / "crissp/backlog/notes.json", '{"text": "no # noqa"}')
    write(root / "README.md", "# App\n" + decided)
    write(root / "docs/how.rst", decided)
    write(root / "docs/notes.txt", decided)
    write(root / ".github/workflows/README.md", "How the CI runs.\n")
    write(root / ".githooks/README.markdown", "The hook.\n")
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root)) == []
    assert gatekeep.gate_of(".github/workflows/README.md") is None
    assert gatekeep.gate_of("crissp/backlog/suites.json") is None
    # a text file can configure a scan (a ZAP rules file, a requirements list): it still drives its gate
    assert gatekeep.gate_of("crissp/testsuite/zap/rules.txt") is not None
    assert gatekeep.gate_of(".githooks/notes.txt") is not None
    write(root / "app/backend/main.py", "x = 1  # noqa\n")
    write(root / "app/frontend/a.css", "/* stylelint-disable */\n")
    write(root / "app/backend/ruff.toml", "# nosemgrep\n")
    git(root, "add", "-A")
    said = gatekeep.check(root, gatekeep.staged(root))
    assert said[:3] == [
        "app/backend/main.py changed, new suppression: # noqa",
        "app/backend/ruff.toml changed (the Python lint (ruff)), new suppression: nosemgrep",
        "app/frontend/a.css changed, new suppression: stylelint-disable",
    ]


def test_a_baseline_may_get_stricter_but_never_looser(tmp_path):
    lint = "crissp/testsuite/lint-baseline.json"
    cover = "crissp/testsuite/coverage-baseline.json"
    old = json.dumps({"app/frontend": {"no-unused-vars": 3}}).encode()
    fewer = json.dumps({"app/frontend": {"no-unused-vars": 2}}).encode()
    more = json.dumps({"app/frontend": {"no-unused-vars": 4}}).encode()
    new_rule = json.dumps({"app/frontend": {"no-unused-vars": 2, "eqeqeq": 1}}).encode()
    assert gatekeep.check(tmp_path, [(lint, old, fewer)]) == []
    assert gatekeep.check(tmp_path, [(lint, old, more)])[0] == f"{lint} changed (a baseline (it may only get stricter))"
    assert gatekeep.check(tmp_path, [(lint, old, new_rule)]) != []  # a new finding kept by the baseline
    up = json.dumps({"accepted": [], "suites": {"tools": {"line": 91.0, "flag": True}}}).encode()
    higher = json.dumps({"accepted": [], "suites": {"tools": {"line": 92.5, "flag": False}}}).encode()
    accepted = json.dumps({"accepted": ["why"], "suites": {"tools": {"line": 95.0}}}).encode()
    assert gatekeep.check(tmp_path, [(cover, up, higher)]) == []
    assert gatekeep.check(tmp_path, [(cover, higher, up)]) != []
    assert gatekeep.check(tmp_path, [(cover, up, accepted)]) != []  # a reason accepted is the product owner's
    assert gatekeep.check(tmp_path, [(cover, None, higher)]) == []  # the first baseline
    assert (
        gatekeep.check(tmp_path, [(cover, up, b"not json")]) != []
        and gatekeep.check(tmp_path, [(cover, up, None)]) != []
    )
    assert gatekeep.check(tmp_path, [(cover, b"[1]", higher)]) != []
    assert gatekeep.check(tmp_path, [(lint, old, old)]) == []  # nothing changed


def test_on_touch_strict_back_to_simpler_waits_for_the_product_owner(tmp_path):
    """E11-F2-03: once a project holds touched legacy functions to the limits (on_touch strict), going back to "simpler"
    loosens a gate: suites.json is the product owner's, so it waits for crissp approve."""
    suites = "crissp/testsuite/suites.json"
    strict = b'{"complexity": {"on_touch": "strict"}}'
    said = gatekeep.check(tmp_path, [(suites, strict, b'{"complexity": {"on_touch": "simpler"}}')])
    assert said[0] == f"{suites} changed (every step crissp runs)" and "crissp approve" in said[-1]


def test_the_clean_paths_may_only_grow(tmp_path):  # E11-F2-02
    clean = "crissp/testsuite/clean-paths.json"
    old = json.dumps({"clean": ["app/backend/shop", "app/frontend"]}).encode()
    wider = json.dumps({"clean": ["app/backend/shop", "app/frontend", "app/worker"]}).encode()
    parent = json.dumps({"clean": ["app"]}).encode()
    fewer = json.dumps({"clean": ["app/frontend"]}).encode()
    assert gatekeep.check(tmp_path, [(clean, old, wider)]) == []
    assert gatekeep.check(tmp_path, [(clean, old, parent)]) == []  # a parent holds its children
    assert gatekeep.check(tmp_path, [(clean, None, old)]) == []  # the first clean part
    assert (
        gatekeep.check(tmp_path, [(clean, old, fewer)])[0] == f"{clean} changed (a baseline (it may only get stricter))"
    )
    assert gatekeep.check(tmp_path, [(clean, old, b'{"clean": "app"}')]) != []
    assert gatekeep.check(tmp_path, [(clean, old, None)]) != []


def test_a_removed_gate_file_and_its_approval(tmp_path):
    root = repo(tmp_path)
    write(root / ".semgrepignore", "app/\n")
    commit(root)
    (root / ".semgrepignore").unlink()
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root))[0] == ".semgrepignore removed (the code scan (Semgrep))"
    assert (
        gatekeep.approve(
            root, [".semgrepignore"], "no longer needed", yes=gatekeep.Yes(ask=lambda q: True), out=io.StringIO()
        )
        == 0
    )
    assert gatekeep.check(root, gatekeep.staged(root)) == []


def test_crissp_check_sees_every_commit_since_the_last_green_one(tmp_path):
    root = repo(tmp_path)
    write(root / "README.md", "x\n")
    commit(root)
    green = git(root, "rev-parse", "HEAD").strip()
    write(root / ".gitleaks.toml", "[allowlist]\npaths = ['.*']\n")
    commit(root, "agent")
    write(root / "README.md", "y\n")
    commit(root, "later")
    said = gatekeep.check(root, gatekeep.since(root, green))
    assert said[0] == ".gitleaks.toml changed (the secrets scan (gitleaks))"
    assert gatekeep.since(root, "no-such-commit") == [] and gatekeep.staged(tmp_path / "none") == []


def test_approve_needs_the_owners_yes_and_a_reason(tmp_path):
    root = repo(tmp_path)
    write(root / "pyproject.toml", "[tool.ruff]\n")
    out = io.StringIO()
    assert gatekeep.approve(root, [], "why", out=out) == 2 and "usage" in out.getvalue()
    assert gatekeep.approve(root, ["pyproject.toml"], "  ", out=io.StringIO()) == 2
    assert gatekeep.approve(root, ["/etc/passwd"], "why", out=io.StringIO()) == 2
    out = io.StringIO()
    assert gatekeep.approve(root, ["pyproject.toml"], "why", yes=gatekeep.Yes(ask=lambda q: False), out=out) == 1
    assert "Not approved yet" in out.getvalue() and approvals_file.approvals(root) == []
    asked = []
    at = lambda: datetime.datetime(2026, 11, 28, 16, 0, tzinfo=datetime.UTC)  # noqa: E731
    assert (
        gatekeep.approve(
            root,
            ["pyproject.toml"],
            "ruff 0.17",
            yes=gatekeep.Yes(ask=lambda q: asked.append(q) or True, now=at),
            out=out,
        )
        == 0
    )
    assert "pyproject.toml (its content now)" in asked[0] and "Why: ruff 0.17" in asked[0]
    entry = approvals_file.approvals(root)[0]
    assert entry == {
        "file": "pyproject.toml",
        "sha256": gatekeep.sha(b"[tool.ruff]\n"),
        "why": "ruff 0.17",
        "by": "Owner",
        "at": "2026-11-28T16:00:00+00:00",
        "via": "terminal",
    }
    assert (
        gatekeep.approve(root, ["pyproject.toml"], "again", yes=gatekeep.Yes(ask=lambda q: True), out=io.StringIO())
        == 0
    )
    assert [a["why"] for a in approvals_file.approvals(root)] == ["again"]  # one per file: the newest


def test_an_approvals_file_that_is_not_one_holds_nothing(tmp_path):
    assert approvals_file.approvals(tmp_path) == []
    write(tmp_path / gatekeep.APPROVALS, "[1]")
    assert approvals_file.approvals(tmp_path) == []
    write(tmp_path / gatekeep.APPROVALS, json.dumps({"approvals": [1, {"file": "a", "sha256": "", "why": ""}]}))
    assert gatekeep.approved(tmp_path, "a", None) is None  # no reason: no approval


def test_the_owners_approve_in_their_agents_own_question_is_the_yes(tmp_path, monkeypatch):
    """F-187: no terminal needed. The agent asks with its app's question tool (Claude Code, Vibe); the app writes the
    owner's answer in its session log, and crissp approve reads it there: the terminal is not asked."""
    root = repo(tmp_path)
    write(root / "pyproject.toml", "[tool.ruff]\n")
    seen = []
    monkeypatch.setattr(
        gatekeep.asked, "answered", lambda r, files, why: seen.append((r, files, why)) or "Mistral Vibe"
    )
    out = io.StringIO()
    never = lambda q: pytest.fail("the terminal is not asked")  # noqa: E731
    assert gatekeep.approve(root, ["pyproject.toml"], " ruff 0.17 ", yes=gatekeep.Yes(ask=never), out=out) == 0
    assert seen == [(root, [("pyproject.toml", b"[tool.ruff]\n")], "ruff 0.17")]
    (entry,) = approvals_file.approvals(root)
    assert entry["via"] == "Mistral Vibe" and entry["why"] == "ruff 0.17"
    assert "approved pyproject.toml" in out.getvalue() and "(Mistral Vibe)" in out.getvalue()


def test_not_asked_yet_says_the_one_question_to_ask(tmp_path):
    root = repo(tmp_path)
    write(root / "pyproject.toml", "[tool.ruff]\n")
    out = io.StringIO()
    assert gatekeep.approve(root, ["pyproject.toml"], "ruff 0.17", yes=gatekeep.Yes(ask=lambda q: False), out=out) == 1
    said = out.getvalue()
    question = gatekeep.asked.question([("pyproject.toml", b"[tool.ruff]\n")], "ruff 0.17")
    assert question in said and "AskUserQuestion" in said and "ask_user_question" in said
    assert "crissp approve pyproject.toml --why 'ruff 0.17'" in said
    assert approvals_file.approvals(root) == []


def test_main_reads_the_files_and_the_reason(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(gatekeep, "approve", lambda root, files, why: calls.append((root, files, why)) or 0)
    assert gatekeep.main(["a.toml", "--why", "because", "b.json"], tmp_path) == 0
    assert calls == [(tmp_path.resolve(), ["a.toml", "b.json"], "because")]
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert gatekeep.main(["--why"]) == 0 and calls[-1] == (tmp_path.resolve(), ["--why"], "")


def test_what_crissp_init_and_repair_write_into_the_gates_is_crissps_own(tmp_path):
    """F-176: a fresh project's first commit passes (init's own suites.json, git hook and agents' guard); a loosening
    an agent made before crissp ran stays the product owner's."""
    root = repo(tmp_path)
    before = gatekeep.gate_files(root)
    write(root / "crissp/testsuite/suites.json", '{"steps": []}\n')
    write(root / ".claude/settings.json", "{}\n")
    write(root / "app/backend/main.py", "print(1)\n")
    at = lambda: datetime.datetime(2026, 11, 28, 16, 0, tzinfo=datetime.UTC)  # noqa: E731
    assert gatekeep.vouch(root, before, "crissp init 0.2.3", now=at) == [
        ".claude/settings.json",
        "crissp/testsuite/suites.json",
    ]
    assert approvals_file.approvals(root)[0] == {
        "file": ".claude/settings.json",
        "sha256": gatekeep.sha(b"{}\n"),
        "why": "written by crissp init 0.2.3",
        "by": "crissp init 0.2.3",
        "at": "2026-11-28T16:00:00+00:00",
    }
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root)) == []
    commit(root)
    write(root / "crissp/testsuite/suites.json", '{"steps": [], "loose": true}\n')  # an agent, before repair
    write(root / "app/backend/pyproject.toml", "[tool.ruff]\n")
    before = gatekeep.gate_files(root)
    write(root / "crissp/testsuite/suites.json", '{"steps": [{"key": "lint"}], "loose": true}\n')  # repair adds
    write(root / ".claude/settings.json", '{"permissions": {}}\n')  # as committed before: crissp's
    assert gatekeep.vouch(root, before, "crissp repair") == [".claude/settings.json"]
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root))[:2] == [
        "app/backend/pyproject.toml changed (ruff, pytest and coverage settings)",
        "crissp/testsuite/suites.json changed (every step crissp runs)",
    ]
    assert (
        gatekeep.approve(
            root, ["crissp/testsuite/suites.json"], "ok", yes=gatekeep.Yes(ask=lambda q: True), out=io.StringIO()
        )
        == 0
    )
    before = gatekeep.gate_files(root)
    write(root / "crissp/testsuite/suites.json", "{}\n")
    assert gatekeep.vouch(root, before, "crissp repair") == ["crissp/testsuite/suites.json"]  # was approved
    assert gatekeep.vouch(root, gatekeep.gate_files(root), "crissp repair") == []  # nothing written


def test_a_folder_without_git_has_its_gate_files_read_from_disk(tmp_path):
    write(tmp_path / "pyproject.toml", "[tool.ruff]\n")
    write(tmp_path / "node_modules/x/eslint.config.js", "x\n")
    write(tmp_path / "app/frontend/eslint.config.mjs", "y\n")
    assert gatekeep.gate_files(tmp_path) == {
        "app/frontend/eslint.config.mjs": b"y\n",
        "pyproject.toml": b"[tool.ruff]\n",
    }


# --- F-203: a new project's starting gates, signed by a platform it trusts for the person who created the project ---

SEED = bytes(range(32))
PLATFORM_KEY = base64.b64encode(signed.public_key(SEED)).decode()
TRUST = ("DevOS", PLATFORM_KEY)  # an example platform: crissp names none of its own
PERSON = "Ann Example <ann@example.org>"
PYPROJECT = '[tool.ruff.lint]\nselect = ["E", "F", "S"]\n\n[tool.coverage.report]\nfail_under = 100\n'
SILENCED = "print(1)  # " + "no" + "qa: T201\n"  # spelled in parts: this file adds no suppression of its own
STARTING = {
    "app/backend/pyproject.toml": PYPROJECT,
    "app/frontend/tsconfig.json": '{"compilerOptions": {"strict": true}}\n',
    "crissp/testsuite/suites.json": '{"steps": [{"key": "backend"}]}\n',
}


def scaffold(tmp_path: Path) -> Path:
    """A new project as a platform's scaffold leaves it: its template's gate files, no commit yet."""
    (tmp_path / "webshop").mkdir()
    root = repo(tmp_path / "webshop")
    for rel, text in STARTING.items():
        write(root / rel, text)
    write(root / "app/backend/main.py", "print(1)\n")
    return root


def baseline_of(root: Path, seed: bytes = SEED, **over) -> str:
    files = {rel: gatekeep.sha((root / rel).read_bytes()) for rel in STARTING}
    payload = {"at": "2026-12-09T10:00:00+00:00", "baseline": root.name, "by": PERSON, "files": files, "via": "DevOS"}
    return signed.make({k: v for k, v in (payload | over).items() if v is not None}, seed)


def test_a_signed_baseline_makes_the_template_gates_the_first_commits_own(tmp_path):
    root = scaffold(tmp_path)
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root))[:3] == [  # without it: the first commit is refused
        "app/backend/pyproject.toml changed (ruff, pytest and coverage settings)",
        "app/frontend/tsconfig.json changed (the TypeScript checks)",
        "crissp/testsuite/suites.json changed (every step crissp runs)",
    ]
    out = io.StringIO()
    before = gatekeep.gate_files(root)
    assert gatekeep.baseline(root, baseline_of(root), before, TRUST, out=out) == 0
    assert "starting gates of webshop" in out.getvalue() and PERSON in out.getvalue()
    trusts = {"approvers": [{"via": "DevOS", "key": PLATFORM_KEY}]}
    assert json.loads((root / gatekeep.APPROVERS).read_text()) == trusts
    first = approvals_file.approvals(root)[0]
    assert first["file"] == "app/backend/pyproject.toml" and first["sha256"] == gatekeep.sha(PYPROJECT.encode())
    assert first["by"] == PERSON and first["via"] == "DevOS (signed baseline)"
    assert first["at"] == "2026-12-09T10:00:00+00:00"
    assert first["why"] == f"the starting gates of webshop, signed by DevOS for {PERSON}"
    assert signed.read(first["signed"], PLATFORM_KEY)["files"]["app/backend/pyproject.toml"] == first["sha256"]
    assert gatekeep.vouch(root, before, "crissp init") == [gatekeep.APPROVERS]  # the key file crissp wrote
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root)) == []  # the first commit passes
    commit(root)
    # later: a ruff rule removed, a new suppression, the key swapped: each the product owner's again
    write(root / "app/backend/pyproject.toml", PYPROJECT.replace(', "S"', ""))
    write(root / "app/backend/main.py", SILENCED)
    write(root / gatekeep.APPROVERS, '{"approvers": [{"via": "DevOS", "key": "bWluZQ=="}]}\n')
    git(root, "add", "-A")
    assert gatekeep.check(root, gatekeep.staged(root))[:3] == [
        "app/backend/main.py changed, new suppression: # " + "no" + "qa",
        "app/backend/pyproject.toml changed (ruff, pytest and coverage settings)",
        "crissp/testsuite/approvers.json changed (who may approve: the owners' passkeys, the platforms' keys)",
    ]
    # and a baseline cannot come again once the project has a commit
    assert gatekeep.baseline(root, baseline_of(root), gatekeep.gate_files(root), TRUST, out=out) == 2
    assert "already has commits" in out.getvalue()


def refused(root: Path, token: str, trust: tuple[str, str] | None = TRUST) -> str:
    out = io.StringIO()
    assert gatekeep.baseline(root, token, gatekeep.gate_files(root), trust, out=out) == 2
    assert approvals_file.approvals(root) == [] and not (root / gatekeep.APPROVERS).exists()  # nothing recorded
    return out.getvalue()


def test_an_unsigned_tampered_or_foreign_baseline_is_refused_and_nothing_is_recorded(tmp_path):
    root = scaffold(tmp_path)
    token = baseline_of(root)
    head, tail = token.split(".")
    unsigned = base64.urlsafe_b64decode(head + "==").decode()
    assert "not signed by the key this project trusts for DevOS" in refused(root, head)  # no signature
    assert "not signed by the key this project trusts for DevOS" in refused(root, unsigned)  # plain JSON
    forged = signed._b64url(signed.canonical(json.loads(unsigned) | {"by": "Mallory <m@example.org>"}))
    assert "not signed by the key" in refused(root, f"{forged}.{tail}")  # tampered after signing
    assert "not signed by the key" in refused(root, baseline_of(root, seed=bytes(32)))  # the agent's own key
    assert "no platform key" in refused(root, token, trust=None)
    assert "no platform key" in refused(root, token, trust=("DevOS", "not a key"))
    write(root / "app/backend/pyproject.toml", PYPROJECT.replace(', "S"', ""))  # loosened after it was signed
    assert "app/backend/pyproject.toml: not the content DevOS signed" in refused(root, token)


@pytest.mark.parametrize(
    "over, says",
    [
        ({"baseline": "another-shop"}, "a baseline of another-shop, not of webshop"),
        ({"via": "Elsewhere"}, "not a baseline"),  # signed with DevOS's key, but naming another platform
        ({"approval": "A-0badc0de"}, "not a baseline"),  # an approve answer is no baseline
        ({"by": ""}, "not a baseline"),
        ({"at": None}, "not a baseline"),
        ({"at": "yesterday"}, "not a baseline"),
        ({"files": {}}, "not a baseline"),
        ({"files": ["app/backend/pyproject.toml"]}, "not a baseline"),
        ({"files": {"app/backend/main.py": "0" * 64}}, "app/backend/main.py: no gate file"),
        ({"files": {"app/backend/ruff.toml": "0" * 64}}, "app/backend/ruff.toml: not the content DevOS signed"),
        ({"files": {"app/backend/pyproject.toml": ""}}, "app/backend/pyproject.toml: not the content DevOS signed"),
    ],
)
def test_a_baseline_says_exactly_this_projects_starting_gates(tmp_path, over, says):
    root = scaffold(tmp_path)
    assert says in refused(root, baseline_of(root, **over))


def test_the_project_trusts_the_platform_keys_it_has(tmp_path):
    """The keys in approvers.json are the ones: a key --trust gives for a platform it names must be that one; without
    --trust, the file's keys count."""
    root = scaffold(tmp_path)
    trusts = {"approvers": [{"via": "DevOS", "key": PLATFORM_KEY}]}
    write(root / gatekeep.APPROVERS, json.dumps(trusts))
    other = base64.b64encode(signed.public_key(bytes(32))).decode()
    out = io.StringIO()
    token = baseline_of(root, seed=bytes(32))
    assert gatekeep.baseline(root, token, gatekeep.gate_files(root), ("DevOS", other), out=out) == 2
    assert "another DevOS key than the one this project trusts" in out.getvalue()
    assert gatekeep.trusted(root) == [TRUST]
    assert gatekeep.baseline(root, baseline_of(root), gatekeep.gate_files(root), None, out=out) == 0
    assert json.loads((root / gatekeep.APPROVERS).read_text()) == trusts  # written once, not again
    for text in ("[]", "{", '{"approvers": [{"via": "GitLab", "key": 1}, "y"]}', '{"approvers": {}}'):
        write(root / gatekeep.APPROVERS, text)
        assert gatekeep.trusted(root) == []


def test_another_platforms_key_is_added_next_to_the_ones_trusted(tmp_path):
    root = scaffold(tmp_path)
    other = base64.b64encode(signed.public_key(bytes(32))).decode()
    write(root / gatekeep.APPROVERS, json.dumps({"approvers": [{"via": "Forge", "key": other}]}))
    out = io.StringIO()
    token = baseline_of(root, via="Forge")  # signed with DevOS's seed, but Forge has another key
    assert gatekeep.baseline(root, token, gatekeep.gate_files(root), None, out=out) == 2
    assert "not signed by the key this project trusts for Forge" in out.getvalue()
    assert gatekeep.baseline(root, baseline_of(root), gatekeep.gate_files(root), TRUST, out=out) == 0
    assert gatekeep.trusted(root) == [("Forge", other), TRUST]
    assert approvals_file.approvals(root)[0]["via"] == "DevOS (signed baseline)"


def test_working_is_every_change_not_committed_yet_untracked_files_too(tmp_path):
    """E11-F4-05: what a turn changed, for the per-function judgement at its end: (file, in HEAD, now)."""
    git(tmp_path, "init", "-q")
    (tmp_path / "kept.py").write_text("a = 1\n")
    (tmp_path / "gone.py").write_text("b = 1\n")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "first")
    (tmp_path / "kept.py").write_text("a = 2\n")
    (tmp_path / "gone.py").unlink()
    (tmp_path / "new.py").write_text("c = 1\n")
    assert sorted(gatekeep.working(tmp_path)) == [
        ("gone.py", b"b = 1\n", None),
        ("kept.py", b"a = 1\n", b"a = 2\n"),
        ("new.py", None, b"c = 1\n"),
    ]
    assert gatekeep.working(tmp_path / "nowhere") == []


def test_a_deadline_may_come_down_or_forward_but_never_go_up_or_later(tmp_path):  # E11-F6-02
    suites = "crissp/testsuite/suites.json"
    steps = [{"ceiling": 50, "by": "2027-01-01"}, {"ceiling": 30, "by": "2027-06-01"}]
    base = {"steps": [{"key": "lint"}], "complexity": {"on_touch": "simpler", "steps": steps}}

    def change(**complexity) -> list[str]:
        after = {**base, "complexity": {**base["complexity"], **complexity}}
        return gatekeep.check(tmp_path, [(suites, json.dumps(base).encode(), json.dumps(after).encode())])

    assert change(steps=[{"ceiling": 40, "by": "2026-12-31"}, steps[1]]) == []  # lower, sooner: no approval
    assert change(steps=[*steps, {"ceiling": 16, "by": "2028-01-01"}]) == []  # a step more
    assert (
        change(steps=[{"ceiling": 50, "by": "2027-03-01"}, steps[1]])[0] == f"{suites} changed (every step crissp runs)"
    )
    assert change(steps=[{"ceiling": 60, "by": "2027-01-01"}, steps[1]])  # a higher ceiling
    assert change(steps=steps[1:])  # a step dropped
    assert change(steps="soon")  # not steps at all
    assert change(steps=steps, on_touch="strict")  # anything else in suites.json is still the product owner's
    first = {"steps": [{"key": "lint"}]}  # a first deadline where there was no complexity block
    after = json.dumps({**first, "complexity": {"steps": steps}}).encode()
    assert gatekeep.check(tmp_path, [(suites, json.dumps(first).encode(), after)]) == []
    odd = json.dumps({**first, "complexity": "strict"}).encode()
    assert gatekeep.check(tmp_path, [(suites, odd, after)])  # a complexity that is no object judges nothing


GATEKEEP = Path(gatekeep.__file__)


def _route_reference(node: ast.AST, modules: set[str], names: set[str]) -> str | None:
    """What in this one node holds a route: a route's module by name, attribute or import, a dict keyed by a route's
    name, or an assignment to ROUTES; None when nothing."""
    if isinstance(node, ast.Name) and node.id in modules | {"ROUTES"}:
        return node.id
    if isinstance(node, ast.Attribute) and node.attr in modules:
        return node.attr
    if isinstance(node, ast.Import | ast.ImportFrom):
        found = {alias.name for alias in node.names} | {getattr(node, "module", None)}
        return ", ".join(sorted(found & modules)) or None
    if isinstance(node, ast.Dict):
        keys = {key.value for key in node.keys if isinstance(key, ast.Constant)}
        return ", ".join(sorted(keys & names)) or None
    return None


def route_references(source: str, routes: dict) -> list[str]:
    """Every place in this source that holds a route of crissp approve (routes: approve_routes.ROUTES)."""
    modules = {module.__name__ for module in routes.values()}
    found = (_route_reference(node, modules, set(routes)) for node in ast.walk(ast.parse(source)))
    return [what for what in found if what]


def test_route_references_see_a_table_under_any_name():
    """covers: E11-F12-06/AC-3: the reviewer's table, a route's module by name, attribute or import, ROUTES"""
    routes = {"test": approve_tests, "amendment": approve_amendment}
    table = 'TABLE = {"test": approve_routes.approve_tests, "amendment": approve_routes.approve_amendment}'
    assert route_references(table, routes) == ["amendment, test", "approve_tests", "approve_amendment"]
    assert route_references("import approve_tests\nfrom x import approve_amendment as a", routes) == [
        "approve_tests",
        "approve_amendment",
    ]
    assert route_references("from approve_amendment import main\nROUTES = 1\napprove_tests.main([])", routes) == [
        "approve_amendment",
        "ROUTES",
        "approve_tests",
    ]
    assert route_references('import os\nx = {"design": 1, 2: 3}\nos.path\nfrom . import y', routes) == []


def test_gatekeep_keeps_no_route_table_and_no_routes_import():
    """covers: E11-F12-06/AC-3: no route in gatekeep.py's source under any name; the routes from approve_routes, so
    a new one (design) is held without a change to this test"""
    assert route_references(GATEKEEP.read_text(), approve_routes.ROUTES) == []


def test_gatekeep_ends_below_its_file_limit_by_qualitys_own_count():
    """covers: E11-F12-06/AC-3: quality's code lines (comments and blank lines left out), below crissp's limit"""
    limit = limits.CRISSP["file_lines"].hard
    lines = len(quality._lines(GATEKEEP.parent, GATEKEEP.name))
    assert lines < limit, f"gatekeep.py has {lines} code lines; its limit is {limit}"


def crissp_approve(root: Path, *argv: str) -> tuple[int, str]:
    """crissp approve through its public entry (gatekeep.main), in its own process: its return code and its output."""
    lib = str(GATEKEEP.parent)
    code = f"import sys; sys.path.insert(0, {lib!r}); import gatekeep; "
    code += "sys.exit(gatekeep.main(sys.argv[2:], sys.argv[1]))"
    done = subprocess.run([sys.executable, "-c", code, str(root), *argv], capture_output=True, text=True, check=False)
    return done.returncode, done.stdout


def test_crissp_approve_test_keeps_its_output_and_return_codes(tmp_path):
    """covers: E11-F12-06/AC-1: the real route through the public entry, a usage error (2) and no tests (1)"""
    usage = (2, approve_tests.USAGE + "\n")
    assert crissp_approve(tmp_path, "test") == usage
    assert crissp_approve(tmp_path, "test", "--by", "Pat") == usage
    assert crissp_approve(tmp_path, "test", "E2-F1-01") == (
        1,
        "No tests of E2-F1-01  (tests/api/E2-F1-01.json, tests/ui/E2-F1-01[-<screen>].json).\n",
    )


def test_crissp_approve_amendment_keeps_its_output_and_return_codes(tmp_path):
    """covers: E11-F12-06/AC-1: the real route through the public entry, a usage error (2), nothing waiting (1)"""
    assert crissp_approve(tmp_path, "amendment", "--by", "Pat") == (2, approve_amendment.USAGE + "\n")
    assert crissp_approve(tmp_path, "amendment") == (
        1,
        "No amendment of any PBI waits (the crissp tool's amend proposes one).\n",
    )
    assert crissp_approve(tmp_path, "amendment", "E2-F1-01") == (1, "E2-F1-01 is not an open PBI of the backlog\n")


def test_crissp_approve_routes_get_the_rest_of_argv_and_the_resolved_root(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-1: each route's main, given the words after its name and the project's root"""
    seen = []

    def route(name):
        def main(argv, root=None):
            seen.append((name, argv, root))
            return len(seen)

        return main

    monkeypatch.setattr(approve_tests, "main", route("test"))
    monkeypatch.setattr(approve_amendment, "main", route("amendment"))
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    assert gatekeep.main(["test", "E2-F1-01", "AC-1"]) == 1
    assert gatekeep.main(["amendment", "E2-F1-01"], tmp_path) == 2
    assert seen == [("test", ["E2-F1-01", "AC-1"], tmp_path.resolve()), ("amendment", ["E2-F1-01"], tmp_path.resolve())]


def test_crissp_approve_a_gates_file_with_why_is_unchanged(tmp_path, monkeypatch):
    """covers: E11-F12-06/AC-4: a gate's change still goes to gatekeep's own approval, with its usage and refusals"""
    root = repo(tmp_path)
    assert crissp_approve(root, "--why", "ruff 0.17") == (2, gatekeep.USAGE + "\n")
    assert crissp_approve(root, "/etc/passwd", "--why", "ruff 0.17") == (2, "/etc/passwd is not in this project\n")
    calls = []
    monkeypatch.setattr(gatekeep, "approve", lambda r, files, why: calls.append((r, files, why)) or 0)
    assert gatekeep.main(["pyproject.toml", "--why", "ruff 0.17"], root) == 0
    assert calls == [(root.resolve(), ["pyproject.toml"], "ruff 0.17")]
