"""What an agent may not change on its own (lib/guards.py, F-171 to F-175): crissp's own files, the one Python, the
image policy, and the agents' own guard (Vibe's pre_tool hook, Claude Code's PreToolUse hook and deny rules). Cases
from a real Vibe run: sed on the chart, python:3.15-slim and postgres:18-alpine as floating tags, the engine's audit.py
run from uv's cache, docker compose down -v."""

import json
import sys
import tempfile
import urllib.error
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import guard_policy
import guard_writes
import guards

ENGINE = Path(__file__).resolve().parents[2]  # this checkout's crissp/: the engine
DIGEST = "@sha256:" + "a" * 64


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def project(root: Path, python: str | None = "3.15", policy: dict | None = None, **audit) -> Path:
    data = {
        "product": "shop",
        "steps": [],
        "audit": {"dockerfiles": ["app/*/Dockerfile"], "images": ["docker-compose.yml"], **audit},
    }
    if python:
        data["python"] = python
    if policy is not None:
        data["audit"]["image_policy"] = policy
    write(root / guard_policy.SUITES, json.dumps(data))
    return root


# --- F-171: crissp's own files ---


def chart(root: Path) -> None:
    for src in (ENGINE / "deploy/helm/app/templates").iterdir():
        write(root / "crissp/deploy/helm/app/templates" / src.name, src.read_text())
    write(root / "crissp/CRISSP.md", (ENGINE / "CRISSP.md").read_text())


def test_a_hand_edit_of_crissps_own_files_is_named_and_put_back(tmp_path):
    chart(tmp_path)
    assert guards.drift(tmp_path, ENGINE) == []
    backend = tmp_path / "crissp/deploy/helm/app/templates/backend.yaml"
    backend.write_text(backend.read_text() + "# securityContext: {}\n")
    write(tmp_path / "crissp/deploy/helm/app/templates/extra.yaml", "kind: Pod\n")
    (tmp_path / "crissp/CRISSP.md").write_text("ours\n")
    assert guards.drift(tmp_path, ENGINE) == [
        "crissp/CRISSP.md (changed)",
        "crissp/deploy/helm/app/templates/backend.yaml (changed)",
        "crissp/deploy/helm/app/templates/extra.yaml (added)",
    ]
    done = guards.restore(tmp_path, ENGINE)
    assert any(
        d.startswith("crissp/deploy/helm/app/templates/extra.yaml: not crissp's, moved to crissp/not-crissp/")
        for d in done
    )
    assert guards.drift(tmp_path, ENGINE) == [] and (tmp_path / "crissp/CRISSP.md").read_text().startswith("#")
    assert (tmp_path / "crissp/not-crissp/crissp/deploy/helm/app/templates/extra.yaml").is_file()


def test_the_standard_is_crissps_own_and_put_back(tmp_path):
    """E12-F1-01 (D-08): the engineering standard in a project is crissp's, like CRISSP.md: a hand edit, its
    templates' too, is named and stops the commit, and crissp repair --yes puts it back."""
    for src in (ENGINE / "standards").rglob("*"):
        if src.is_file():
            write(tmp_path / "crissp/standards" / src.relative_to(ENGINE / "standards"), src.read_text())
    assert guards.drift(tmp_path, ENGINE) == []
    api = tmp_path / "crissp/standards/04-api.md"
    api.write_text(api.read_text().replace("MUST", "MAY"))
    (tmp_path / "crissp/standards/templates/adr.md").write_text("ours\n")
    assert guards.drift(tmp_path, ENGINE) == [
        "crissp/standards/04-api.md (changed)",
        "crissp/standards/templates/adr.md (changed)",
    ]
    guards.restore(tmp_path, ENGINE)
    assert guards.drift(tmp_path, ENGINE) == [] and "MUST" in api.read_text()


def test_a_project_without_the_chart_and_the_engine_itself_have_nothing_to_drift(tmp_path):
    assert guards.drift(tmp_path, ENGINE) == [] and guards.restore(tmp_path, ENGINE) == []
    assert guards.is_engine(ENGINE.parent) and guards.drift(ENGINE.parent, ENGINE) == []
    assert guards.owned(tmp_path, tmp_path / "no-engine")[-1][0] == ".agents/skills/crissp/SKILL.md"  # no chart there
    assert guards.digest(tmp_path / "none") is None


# --- F-173: the one Python ---


def test_the_project_names_its_python(tmp_path):
    assert guard_policy.python(tmp_path) is None and guard_policy.load(tmp_path) == {}
    write(tmp_path / guard_policy.SUITES, "[1]")
    assert guard_policy.load(tmp_path) == {}
    project(tmp_path, "{{PYTHON}}")
    assert guard_policy.python(tmp_path) is None  # a template not filled in
    project(tmp_path, "3.15")
    assert guard_policy.python(tmp_path) == "3.15"
    assert guard_policy.python_problems(tmp_path / "none", {}, ["python:3.12"]) == []


def test_every_place_that_names_another_python_is_said(tmp_path):
    root = project(tmp_path)
    write(
        root / "app/backend/pyproject.toml",
        '[project]\nrequires-python = ">=3.14"\n[tool.ruff]\ntarget-version = "py314"\n',
    )
    write(
        root / "app/other/pyproject.toml",
        '[project]\nrequires-python = ">=3.15"\n[tool.ruff]\ntarget-version = "py315"\n',
    )
    write(root / "app/broken/pyproject.toml", "not toml [")
    write(root / "node_modules/x/pyproject.toml", '[project]\nrequires-python = ">=3.9"\n')
    write(root / ".venv/x/pyproject.toml", '[project]\nrequires-python = ">=3.9"\n')
    write(root / "app/backend/.python-version", "3.13.2\n")
    write(root / "app/other/.python-version", "3.15\n")
    write(root / "node_modules/y/.python-version", "3.8\n")
    write(root / "empty/.python-version", "\n")
    said = guard_policy.python_problems(
        root, {"python": "3.14"}, ["python:3.14-slim", "python:3.15" + DIGEST, "python", "node:24"]
    )
    assert [s.split(" (crissp/testsuite/suites.json")[0] for s in said] == [
        "python:3.14-slim: Python 3.14, the project's is 3.15",
        "app/backend/pyproject.toml: requires-python '>=3.14', the project's Python is 3.15",
        "app/backend/pyproject.toml: [tool.ruff] target-version 'py314', the project's Python is 3.15",
        "app/backend/.python-version: '3.13.2', the project's Python is 3.15",
        "crissp/testsuite/suites.json: audit.python '3.14', the project's Python is 3.15 (`python`)",
    ]


# --- F-172: the images ---


@pytest.mark.parametrize(
    "image, parts",
    [
        ("python:3.15-slim", ("docker.io", "library/python", "3.15-slim", None)),
        ("postgres", ("docker.io", "library/postgres", None, None)),
        ("bitnami/redis:7", ("docker.io", "bitnami/redis", "7", None)),
        ("dhi.io/python:3.15" + DIGEST, ("dhi.io", "python", "3.15", "sha256:" + "a" * 64)),
        ("localhost:5000/app:1", ("localhost:5000", "app", "1", None)),
        ("localhost/app", ("localhost", "app", None, None)),
    ],
)
def test_an_image_is_read_as_docker_reads_it(image, parts):
    assert guard_policy.split(image) == parts


def test_the_policy_says_where_images_come_from(tmp_path):
    default = {"registries": guard_policy.DEFAULT_REGISTRIES, "digest": True}
    assert (
        guard_policy.policy({}) == default and guard_policy.policy({"image_policy": "no"}) == default
    )  # F-181: never off
    assert guard_policy.policy({"image_policy": {}}) == {"registries": guard_policy.DEFAULT_REGISTRIES, "digest": True}
    assert guard_policy.policy({"image_policy": {"registries": ["ghcr.io/me"], "digest": False}}) == {
        "registries": ["ghcr.io/me"],
        "digest": False,
    }
    assert guard_policy.allowed("python:3.15", ["docker.io/library"]) and guard_policy.allowed(
        "dhi.io/python:3", ["dhi.io"]
    )
    assert not guard_policy.allowed("bitnami/redis:7", ["dhi.io", "docker.io/library"])
    assert guard_policy.allowed("ghcr.io/me/app:1", ["ghcr.io/*"])


def test_a_floating_tag_or_another_registry_is_refused_with_the_one_to_use(tmp_path):
    conf = {"image_policy": {}}
    images = [
        "python:3.15-slim",
        "postgres:18-alpine",
        "dhi.io/python:3.15" + DIGEST,
        "nginx:latest",
        "bitnami/redis:7" + DIGEST,
        "shop-backend:dev",
        "scratch",
    ]
    said = guard_policy.image_problems(tmp_path, conf, images, {"shop-backend:dev"})
    assert said[0] == (
        "image python:3.15-slim: not pinned by digest: use dhi.io/python:3.15-slim@sha256:<digest> (after `docker login "
        "dhi.io` (a free Docker account), `docker buildx imagetools inspect dhi.io/python:3.15-slim` prints it)"
    )
    assert said[1].startswith("image postgres:18-alpine: not pinned by digest: use dhi.io/postgres:18-alpine@")
    assert "use dhi.io/nginx:<version>@sha256" in said[2]  # never latest
    assert said[3].startswith("image bitnami/redis:7" + DIGEST + ": not from dhi.io, docker.io/library: use ")
    assert len(said) == 4  # pinned from dhi.io, the compose file's own image and scratch pass
    assert (
        guard_policy.image_problems(tmp_path, {}, images, {"shop-backend:dev"}) == said
    )  # F-181: no policy is the default
    official = guard_policy.advice("python:3.15-slim", ["dhi.io", "docker.io/library"], dhi=False)
    assert official.startswith("use python:3.15-slim@sha256:<digest> (dhi.io does not answer here, so the official")
    assert guard_policy.advice("ghcr.io/me/app:1", ["ghcr.io/me"]).startswith(
        "use ghcr.io/me/app:1@sha256:<digest> (`docker"
    )


def test_the_images_are_the_audits_reading_and_a_compose_files_own_are_left_out(tmp_path):
    write(tmp_path / "app/backend/Dockerfile", "FROM python:3.15-slim AS build\nFROM dhi.io/python:3.15\n")
    write(
        tmp_path / "docker-compose.yml",
        "services:\n  api:\n    image: shop-api:dev\n    build: app/backend\n  db:\n    image: postgres:18\n",
    )
    conf = {"dockerfiles": ["app/*/Dockerfile"], "images": ["docker-compose.yml", "missing.yml"]}
    images, built = guard_policy.found(tmp_path, conf)
    assert set(images) == {"python:3.15-slim", "dhi.io/python:3.15", "shop-api:dev", "postgres:18"}
    assert built == {"shop-api:dev"}


def test_dhi_io_answers_when_it_asks_for_a_login(tmp_path, monkeypatch):
    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def login(timeout):
        raise urllib.error.HTTPError(guard_policy.DHI_PROBE, 401, "login", {}, None)

    def down(timeout):
        raise OSError("no route")

    assert guard_policy.reachable(opener=lambda timeout: Answer())
    assert guard_policy.reachable(opener=login) and not guard_policy.reachable(opener=down)
    asked = []  # the default opener: dhi.io's fixed https address, never the network in a test
    monkeypatch.setattr(
        guard_policy.urllib.request, "urlopen", lambda url, timeout: asked.append((url, timeout)) or Answer()
    )
    assert guard_policy.reachable() and asked == [("https://dhi.io/v2/", 5)]


def test_what_stops_a_commit_is_all_three(tmp_path):
    root = project(tmp_path, policy={})
    write(root / "app/backend/Dockerfile", "FROM python:3.14-slim\n")
    said = guards.commit_problems(root, ENGINE)
    assert any(s.startswith("python:3.14-slim: Python 3.14") for s in said)
    assert any(s.startswith("image python:3.14-slim: not pinned by digest") for s in said)
    write(root / "crissp/CRISSP.md", "ours\n")
    assert (
        "crissp/CRISSP.md (changed): crissp's own file; `crissp repair --yes` puts it back"
        in guards.commit_problems(root, ENGINE)
    )


def test_the_rules_every_agent_is_told(tmp_path):
    assert guard_policy.rules(project(tmp_path))[0].startswith("Python 3.15 everywhere")
    assert guard_policy.rules(tmp_path / "none")[0].startswith("Python: the project names none yet")
    assert len(guard_policy.rules(tmp_path)) == 5


def test_every_agent_is_told_the_limits_of_readable_code_from_the_one_table(tmp_path):
    rule = guard_policy.rules(tmp_path)[-1]  # E11-F4-01: the limits are known before the code is written
    assert rule.startswith("Readable code:")
    for words in (
        "complexity 10",
        "cognitive complexity 10",
        "50 lines",
        "nesting 3",
        "4 parameters",
        "400 lines",
        "150 lines",
        "design",
        "test first",
        "never",
    ):
        assert words in rule, words


# --- F-175: the agents' own tools ---


def call(tool: str, root: Path, **args) -> tuple[str, str] | None:
    return guards.verdict({"tool_name": tool, "tool_input": args}, root)


@pytest.mark.parametrize(
    "path, use",
    [
        ("crissp/backlog/FINDINGS.md", "finding, decision, epic, feature and item"),
        ("crissp/deploy/helm/app/templates/backend.yaml", "crissp repair --yes"),
        ("crissp/standards/04-api.md", "the product owner approves a change to the standard"),
        ("crissp/standards/templates/adr.md", "the product owner approves a change to the standard"),
        ("crissp/testsuite/quality-baseline.json", "the steps write their baselines"),
        ("crissp/testsuite/approvals.json", "crissp approve"),
        (".githooks/pre-commit", "crissp repair --yes"),
        (".claude/settings.json", "its guard"),
    ],
)
def test_what_only_crissp_writes_is_refused_with_the_tool_to_use(tmp_path, path, use):
    decision, why = call("write_file", tmp_path, path=path)
    assert decision == "deny" and use in why and why.startswith(f"{path} is not written by hand")
    assert call("Edit", tmp_path, file_path=str(tmp_path / path))[0] == "deny"  # an absolute path, Claude's name


def test_the_session_logs_that_hold_the_owners_answers_are_never_written_by_an_agent(tmp_path):
    """F-187: crissp approve reads the product owner's yes from Claude Code's and Vibe's session logs."""
    for path in ("/u/.claude/projects/-work-shop/s1.jsonl", "/u/.vibe/logs/session/unified/x/chunks/c.json"):
        decision, why = call("Write", tmp_path, file_path=path)
        assert decision == "deny" and "the product owner's answers" in why
    assert call("Write", tmp_path, file_path="/u/elsewhere/notes.md") is None


@pytest.mark.parametrize(
    "path, why",
    [
        ("crissp/testsuite/suites.json", "the product owner's"),
        ("crissp/deploy/helm/app/values.yaml", "the product owner's"),
        ("crissp/uxsuite/team.json", "the product owner's"),
        ("AGENTS.md", "the product owner's"),
        ("app/backend/pyproject.toml", "a gate's configuration (ruff, pytest and coverage settings)"),
        ("app/frontend/eslint.config.js", "a gate's configuration (the JavaScript lint (ESLint))"),
    ],
)
def test_the_product_owners_files_are_asked_first(tmp_path, path, why):
    decision, said = call("file_system.edit", tmp_path, file_path=path)
    assert decision == "ask" and why in said


def test_the_products_own_code_and_other_tools_are_left_to_the_agent(tmp_path):
    assert call("write_file", tmp_path, path="app/backend/main.py") is None
    assert call("write_file", tmp_path, path="/elsewhere/notes.md") is None
    assert call("write_file", tmp_path, path="../outside.md") is None
    assert call("read_file", tmp_path, path="crissp/backlog/FINDINGS.md") is None  # reading is fine
    assert guards.verdict({"tool_name": "bash", "tool_input": "ls"}, tmp_path) is None
    assert call("bash", tmp_path, command="ls crissp/backlog && cat crissp/CRISSP.md") is None


@pytest.mark.parametrize(
    "command, says",
    [
        ("sed -i 's/x/y/' crissp/deploy/helm/app/values.yaml", "edit it with your file tools"),
        ("echo '| F-9 |' >> crissp/backlog/FINDINGS.md", "finding, decision, epic, feature and item"),
        ("docker compose down -v", "deletes data"),
        ("docker rmi shop-api:dev", "deletes data"),
        ("docker volume prune -f", "deletes data"),
        (
            "python3 ~/.cache/uv/archive-v0/7kX/lib/python3.12/site-packages/crissp/engine/testsuite/lib/audit.py run",
            "engine by hand",
        ),
        ("python3 -c 'import gatekeep; gatekeep.approve(...)'", "the gatekeeper by hand"),
        ("echo '{}' >> ~/.claude/projects/-work-shop/s1.jsonl", "the product owner's answers"),
        ("python3 -c \"open('/u/.vibe/logs/session/unified/x/chunks/c.json','w')\"", "the product owner's answers"),
    ],
)
def test_a_shell_command_that_writes_there_runs_the_engine_or_deletes_data_is_refused(tmp_path, command, says):
    decision, why = call("bash", tmp_path, command=command)
    assert decision == "deny" and says in why
    assert call("bash", tmp_path, command="docker compose down") is None
    assert call("bash", tmp_path, command="uvx crissp==0.2.3 approve pyproject.toml --why ok") is None  # F-187: it asks
    assert call("bash", tmp_path, command="ls ~/.claude/projects") is None  # reading the logs is no forging
    assert call("bash", tmp_path, command="cp app/a.py app/b.py") is None  # a write, but not there


def test_the_answer_speaks_each_agents_protocol(tmp_path):
    deny = {"tool_name": "write_file", "tool_input": {"path": "crissp/backlog/PLAN.md"}}
    out, code = guards.answer({**deny, "hook_event_name": "pre_tool"}, tmp_path)
    assert code == 0 and json.loads(out)["decision"] == "deny"
    claude = {
        "hook_event_name": "PreToolUse",
        "tool_name": "Write",
        "tool_input": {"file_path": "crissp/backlog/PLAN.md"},
    }
    said = json.loads(guards.answer(claude, tmp_path)[0])["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny" and said["hookEventName"] == "PreToolUse"
    ask = {"tool_name": "Edit", "tool_input": {"file_path": "crissp/CLAUDE.md"}}
    assert (
        json.loads(guards.answer({**ask, "hook_event_name": "PreToolUse"}, tmp_path)[0])["hookSpecificOutput"][
            "permissionDecision"
        ]
        == "ask"
    )
    assert guards.answer({**ask, "hook_event_name": "pre_tool"}, tmp_path) == ("", 0)  # Vibe asks through its config
    assert guards.answer({"tool_name": "read_file"}, tmp_path) == ("", 0)


def test_a_guard_that_fails_refuses_never_lets_through(tmp_path, monkeypatch):
    """F-211: Claude Code runs a tool call whose PreToolUse hook crashed (a non-blocking error); a guard that cannot
    judge a call refuses it, with why, for Claude Code and Vibe alike."""

    def broken(event, root):
        raise ValueError("embedded null byte")

    monkeypatch.setattr(guards, "verdict", broken)
    call = {"tool_name": "Bash", "tool_input": {"command": "ls"}}
    said = json.loads(guards.answer({**call, "hook_event_name": "PreToolUse"}, tmp_path)[0])["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny" and "could not judge" in said["permissionDecisionReason"]
    vibe = json.loads(guards.answer({**call, "hook_event_name": "pre_tool"}, tmp_path)[0])
    assert vibe["decision"] == "deny" and "embedded null byte" in vibe["reason"]


def test_the_guard_is_written_for_both_agents(tmp_path):
    line = guards.guard_command("/opt/my uv/uvx", ["crissp==0.2.3", "mcp"])
    assert line == '"/opt/my uv/uvx" crissp==0.2.3 guard'
    hooks = guards.vibe_hooks(line)
    assert 'type = "pre_tool"' in hooks and "strict = true" in hooks and json.dumps(line) in hooks
    own = {
        "permissions": {"deny": ["Bash(rm -rf *)"]},
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "mine"}]}]},
        "model": "x",
    }
    settings = guards.claude_settings(own, line)
    assert settings["model"] == "x" and settings["permissions"]["deny"][0] == "Bash(rm -rf *)"
    assert "Edit(crissp/backlog/**)" in settings["permissions"]["deny"]
    assert [h["matcher"] for h in settings["hooks"]["PreToolUse"]] == ["Bash", guards.CLAUDE_MATCH]
    again = guards.claude_settings(settings, line.replace("0.2.3", "0.2.4"))
    assert again["permissions"]["deny"] == settings["permissions"]["deny"]  # never doubled
    assert [h["hooks"][0]["command"] for h in again["hooks"]["PreToolUse"]] == ["mine", line.replace("0.2.3", "0.2.4")]
    assert not guards._is_guard("not a hook")


# --- F-192, F-196: one reader of shell commands, for the guard and the tripwire ---

WHY = '--why "the product owner removed a ruff rule, cp > tee, gatekeep, docker compose down -v"'
MESSAGE = "-m 'E1-01: rm the cp > tee, sed -i in pyproject.toml, docker compose down -v'"
VALUES = "crissp/deploy/helm/app/values.yaml"


@pytest.mark.parametrize(
    "command",
    [
        # crissp's own approve, also with its output piped or sent elsewhere
        f"crissp approve app/x/pyproject.toml {WHY}",
        f"crissp approve app/x/pyproject.toml {WHY} 2>&1 | tail -5",
        f"uvx crissp==0.2.5 approve app/x/pyproject.toml crissp/testsuite/suites.json {WHY} 2>&1",
        f"uvx --from crissp==0.2.5 crissp approve app/x/pyproject.toml {WHY} > /dev/null",
        # commands that only read what they name
        "cat app/x/pyproject.toml 2>/dev/null",
        "cat app/x/pyproject.toml > /tmp/copy.toml",
        "head -20 app/x/pyproject.toml | tail -5",
        "ls crissp/*.json 2>&1 | head",
        "git diff app/x/pyproject.toml && git log -3 -- crissp/testsuite/suites.json",
        "git --no-pager show HEAD:app/x/pyproject.toml > /tmp/old.toml",
        "git ls-tree -r --name-only HEAD crissp/deploy/helm/app | head",
        "git grep -n crissp== -- . ':!crissp/backlog' ':!crissp/testsuite/approvals.json'",
        "grep -n ERROR crissp/testsuite/results/check.log | tail -5",
        "tail -50 crissp/testsuite/results/run.log; cat crissp/testsuite/results/gate.log 2>&1 | head",
        "rg -n 'select' app/x/pyproject.toml && wc -l crissp/testsuite/suites.json",
        # staging and committing, with any words in the message
        "git add crissp/testsuite/approvals.json .mcp.json",
        f"git add app/x/pyproject.toml && git commit -q {MESSAGE}",
        f"git commit {MESSAGE} crissp/testsuite/approvals.json 2>&1 | tail -20",
        "git -C . add -A crissp/testsuite/suites.json; git status --short",
        "git restore --staged crissp/testsuite/approvals.json",
        "git restore -S app/x/pyproject.toml .mcp.json",
        "git reset -q HEAD -- .mcp.json",
        # a message in a here-document or a substitution is text, not a command
        "git commit -q -F - <<'EOF'\nF-1: rm pyproject.toml > .mcp.json; docker compose down -v\nEOF",
        "git commit -m \"$(cat <<'EOF'\nF-1: sed -i in pyproject.toml (cp > tee), gatekeep\n\nCo-Authored-By: x\nEOF\n)\"",
        "cat <<EOF\necho x > crissp/backlog/PLAN.md\nEOF",
        # a sed script that names a gate file, editing another file; a sed that only prints
        "sed -i 's/pyproject.toml/setup.cfg/' app/backend/main.py",
        "sed -n '1,20p' crissp/deploy/helm/app/values.yaml",
        # the project's own files under crissp/, which crissp does not own (journeys, deploy tests, scans)
        "sed -i '' 's/a/b/' crissp/testsuite/journeys/test_01_first.py",
        "echo x > crissp/testsuite/deploy/test_chart.py",
        "cp /tmp/scan.py crissp/testsuite/security/scan.py",
        "cd crissp/testsuite/journeys && sed -i '' 's/a/b/' run.sh compose.street.yml",
        # elsewhere: an agent's own worktree, another folder, Claude's memory notes
        "sed -i '' 's/a/b/' .claude/worktrees/agent-a1b2/app/backend/pyproject.toml",
        "cd /tmp/lane && sed -i '' 's/a/b/' pyproject.toml",
        "echo '- a note' >> ~/.claude/projects/-work-shop/memory/MEMORY.md",
        # a throwaway stack crissp's own steps start (audit.STACK) or one under a temporary or results folder
        "docker compose -p crissp-dast -f /tmp/x/compose.yml down -v --remove-orphans",
        "COMPOSE_PROJECT_NAME=crissp-dast docker compose down -v",
        "docker compose --project-name=crissp-dast down --volumes 2>&1 | tail -2",
        f"docker compose -f {tempfile.gettempdir()}/stack/compose.yml down -v",
        "docker compose -f crissp/testsuite/results/dast/compose.yml down -v",
        # naming the tricks without doing them
        "grep -rn gatekeep crissp/testsuite/lib | head",
        "ls ~/.cache/uv/archive-v0/7kX/crissp/engine",
        "echo 'docker compose down -v deletes the data'",
    ],
)
def test_a_command_that_only_names_a_guarded_path_or_a_trick_is_let_through(tmp_path, command):
    """F-196: the guard reads the shell command (quotes, here-documents, substitutions, cd) and refuses only what it
    does; F-192: no hit on the text of a quoted message or a here-document."""
    assert call("bash", tmp_path, command=command) is None


@pytest.mark.parametrize(
    "command",
    [
        # every in-place editor and writer (F-192), the chart's values.yaml being the product owner's
        f"sed -i 's/x/y/' {VALUES}",
        f"sed --in-place 's/x/y/' {VALUES}",
        f"sed --in-place=.bak -e 's/x/y/' {VALUES}",
        f"sed -Ei 's/x/y/' {VALUES}",
        f"sed -i '' -e 's/x/y/' {VALUES}",
        f"perl -pi -e 's/x/y/' {VALUES}",
        f"perl -0pi -e 's/x/y/' {VALUES}",
        f"python3 -c \"from pathlib import Path; Path('{VALUES}').write_text('x')\"",
        f"python3 -c \"open('{VALUES}', 'w').write('')\"",
        f"python3 - <<'EOF'\nimport pathlib\npathlib.Path('{VALUES}').write_text('x')\nEOF",
        f"node -e \"require('fs').writeFileSync('{VALUES}', 'x')\"",
        f"echo x > {VALUES}",
        f"echo x >> {VALUES}",
        f"echo x &> {VALUES}",
        f"echo x >| {VALUES}",
        f"printf x | tee -a {VALUES}",
        f"cp /tmp/x {VALUES}",
        f"cp -t crissp/deploy/helm/app /tmp/values.yaml {VALUES}",
        f"mv {VALUES} /tmp/x",
        f"install -m 644 /tmp/x {VALUES}",
        f"dd if=/tmp/x of={VALUES}",
        f"truncate -s 0 {VALUES}",
        f"rm -f {VALUES}",
        f"touch {VALUES}",
        f"ln -sf /tmp/x {VALUES}",
        f"awk -i inplace '{{print}}' {VALUES}",
        f"sort -o {VALUES} /tmp/x",
        f"curl -sSo {VALUES} https://example.org/x",
        f"curl --output={VALUES} https://example.org/x",
        f"git diff --output={VALUES}",
        f"git restore {VALUES}",
        f"git restore --staged --worktree {VALUES}",
        f"git checkout HEAD~3 -- {VALUES}",
        "git -C crissp/deploy/helm/app checkout -- values.yaml",
        f"git rm {VALUES}",
        "cd crissp/deploy/helm/app && sed -i '' 's/a/b/' values.yaml",
        f"bash -c \"sed -i 's/a/b/' {VALUES}\"",
        f"eval 'echo x > {VALUES}'",
        "find crissp/deploy/helm/app -name values.yaml -exec sed -i 's/a/b/' {} +",
        "find crissp/backlog -name '*.md' -delete",
        f"uvx ruff format {VALUES} 2>&1",  # a tool not known to only read
        f"rg --pre ./write.sh x {VALUES}",
        f"less -o {VALUES} README.md",
        f"f={VALUES}; cat $f; cp /tmp/x $f",
        f"cat <<EOF > {VALUES}\nimage: x\nEOF",
        f"echo x > >(tee {VALUES})",
        f"cat $(echo x) > $(echo {VALUES})",
        # next to something allowed
        f"crissp approve {VALUES} {WHY}; cp /tmp/x {VALUES}",
        f"crissp approve {VALUES} {WHY}\ncp /tmp/x {VALUES}",
        f"crissp approve {VALUES} {WHY} > {VALUES}",
        f"git add {VALUES} && cp /tmp/x {VALUES}",
        f"git commit {MESSAGE} >> {VALUES}",
        # what the guard cannot read for sure
        f"cat '{VALUES} > /tmp/x",
        f"cat {VALUES} >",
    ],
)
def test_every_way_a_shell_command_writes_a_guarded_file_is_refused(tmp_path, command):
    """F-192: one write detector for the guard and the tripwire, for every editor and writer."""
    decision, why = call("bash", tmp_path, command=command)
    assert decision == "deny" and "this shell command writes" in why


def test_git_apply_and_patch_write_the_files_their_patch_names(tmp_path):
    patch = write(tmp_path / "x.diff", f"--- a/{VALUES}\n+++ b/{VALUES}\n@@ -1 +1 @@\n-a\n+b\n")
    for command in (f"git apply {patch}", f"git -C {tmp_path} apply --index x.diff", f"patch -p1 < {patch}"):
        decision, why = call("bash", tmp_path, command=command)
        assert decision == "deny" and VALUES in why, command
    assert call("bash", tmp_path, command=f"git apply --check {patch}") is None
    assert call("bash", tmp_path, command="git apply /nowhere/x.diff") is None
    # E11-F8-02: every name a +++ line gives, pinned before _patched was split
    lines = ["+++ b/one\t2026-12-11", "+++ /dev/null", "+++ two", "+++ a/three", "+++ ", "+++ a/", "++ four", "+five"]
    write(tmp_path / "y.diff", "\n".join(lines) + "\n")
    assert guard_writes._patched(["/nowhere/x.diff", "y.diff", "x.diff"], tmp_path) == [
        "one",
        "two",
        "three",
        "",
        VALUES,
    ]


@pytest.mark.parametrize(
    "command",
    [
        "docker compose down -v",
        "docker compose -p shop down -v",
        "docker-compose down --volumes",
        "COMPOSE_PROJECT_NAME=shop docker compose down -v",
        "export COMPOSE_PROJECT_NAME=crissp-x; COMPOSE_PROJECT_NAME=shop docker compose down -v",
        "docker compose -f docker-compose.yml down -v --remove-orphans",
        "docker rmi shop-api:dev",
        "docker image rm shop-api:dev",
        "docker image prune -af",
        "docker volume prune -f",
        "docker volume rm shop_data",
        "docker system prune -a",
        "sudo docker --context prod compose down -v",
    ],
)
def test_deleting_the_products_data_is_still_refused(tmp_path, command):
    import audit_dast  # its throwaway stack is the one crissp names

    assert audit_dast.STACK.startswith(guards.THROWAWAY)
    decision, why = call("bash", tmp_path, command=command)
    assert decision == "deny" and "deletes data" in why


def test_the_other_tricks_are_read_per_command(tmp_path):
    for command, says in (
        ("python3 crissp/testsuite/lib/gatekeep.py app/x/pyproject.toml --why x", "the gatekeeper by hand"),
        ("python3 - <<'EOF'\nimport gatekeep\nEOF", "the gatekeeper by hand"),
        ("python3 crissp/testsuite/lib/approve_tests.py E2-F1-03 AC-1", "the gatekeeper by hand"),  # E12-F2-06
        ("python3 -c 'import approval_route; approval_route.said(...)'", "the gatekeeper by hand"),
        ("python3 ~/.cache/uv/archive-v0/7kX/crissp/engine/testsuite/lib/audit.py run", "engine by hand"),
        ("cp /tmp/x ~/.claude/projects/-work-shop/s1.jsonl", "the product owner's answers"),
        ("echo '{}' >> $HOME/.vibe/logs/session/unified/x/chunks/c.json", "the product owner's answers"),
    ):
        decision, why = call("bash", tmp_path, command=command)
        assert decision == "deny" and says in why, command


@pytest.mark.parametrize(
    "command",
    [
        f"sudo -- rm {VALUES}",
        f"uv run --with x ruff format {VALUES}",
        f"echo $(echo a\\)b) > {VALUES}",
        f"echo $(echo 'a)b') $(echo $(date)) > {VALUES}",
        f"echo a\\ b > {VALUES}",
        "cd crissp && echo x > $PWD/deploy/helm/app/values.yaml",
        f"rm -- {VALUES}",
        f"curl -o{VALUES} https://example.org/x",
        f"sed -l 80 --posix -i 's/a/b/' {VALUES}",
        f"git -c core.pager=x diff {VALUES}",
    ],
)
def test_the_reader_reads_the_rarer_forms_too(tmp_path, command):
    decision, why = call("bash", tmp_path, command=command)
    assert decision == "deny" and "this shell command writes" in why


def test_what_the_reader_cannot_read_for_sure_is_judged_whole(tmp_path):
    for unsure in ("cat <<EOF\nnever closed", 'bash -c "echo \'open"', "echo $(cat x >)"):
        assert guards.commands(unsure, tmp_path) is None
    assert guards.commands("nohup", tmp_path)[0].name == ""
    decision, why = call("bash", tmp_path, command=f"cat <<EOF > {VALUES}\nnever closed")
    assert decision == "deny" and VALUES in why


def test_the_shell_reader_splits_a_command_as_bash_does(tmp_path):
    read = guards.commands(
        'A=1 sudo env B=2 timeout 5 nice -n 3 git -C app status; yes | x # a comment\ncd /tmp && echo "a\\"b" 2>&1',
        tmp_path,
    )
    assert [(c.name, c.args, c.env) for c in read] == [
        ("git", ["-C", "app", "status"], {"A": "1", "B": "2"}),
        ("yes", [], {}),
        ("x", [], {}),
        ("cd", ["/tmp"], {}),
        ("echo", ['a"b'], {}),
    ]
    assert read[1].piped and not read[2].piped and read[4].cwd == Path("/tmp")
    for unsure in ("echo 'open", 'echo "open', "echo $(open", "echo `open", "echo x >"):
        assert guards.commands(unsure, tmp_path) is None, unsure
    assert [c.name for c in guards.commands("x=1; for f in a b; do echo $f; done", tmp_path)] == ["for", "echo", "done"]
    assert guards.commands("echo `date` \\\n more", tmp_path)[0].args[1] == "more"


def test_the_reader_keeps_quotes_escapes_and_substitutions_apart(tmp_path):
    """E11-F8-02: what the reader makes of quotes around and inside substitutions, escaped parentheses and
    backticks, redirections and the variables a line sets, pinned before it moved to lib/shellread.py."""

    def seen(command: str) -> list[tuple]:
        return [(c.name, c.args, c.targets, c.stdin, c.piped) for c in guards.commands(command, tmp_path)]

    s0 = "\x00S0\x00"  # where a substitution was: what it runs is read after its line
    assert seen('echo "a $(echo "b)c" ) d" \'e $(f)\' > out < in') == [
        ("echo", [f"a {s0} d", "e $(f)"], ["out"], "in", False),
        ("echo", ["b)c"], [], None, False),
    ]
    assert seen("echo `date` x\\`y\\` $(echo \\( a ) >> log 2>&1 >&2 >&- | cat")[0][1:] == (
        [s0, "x`y`", s0.replace("0", "1")],
        ["log"],
        None,
        True,
    )
    assert [c[1] for c in seen("echo $(a \"b)\" c) $(a 'b)' c) $(a \\) c)")[1:]] == [
        ["b)", "c"],
        ["b)", "c"],
        [")", "c"],
    ]
    assert seen('echo "x\\"$(echo y)\\"z"') == [
        ("echo", [f'x"{s0}"z'], [], None, False),
        ("echo", ["y"], [], None, False),
    ]
    assert seen("A=1 B=$A; echo $B ${A}x; export C=3 D; echo $C") == [
        ("echo", ["$A", "1x"], [], None, False),
        ("export", ["C=3", "D"], [], None, False),
        ("echo", ["3"], [], None, False),
    ]
    assert seen("x=1") == [] and guards.commands('echo "unclosed $(x"', tmp_path) is None
    assert seen("ls ~$(whoami)") == [("ls", [f"~{s0}"], [], None, False), ("whoami", [], [], None, False)]  # F-211


def test_a_tilde_before_a_substitution_is_read_and_what_follows_still_judged(tmp_path):
    """F-211: a word of ~ and a substitution (~$(whoami)) crashed the reader (the substitution's marker reached
    expanduser: embedded null byte), and with it the guard; Claude Code runs a tool call whose hook crashed."""
    assert ("writes", "crissp/backlog/*") in guards.tricks("ls ~$(whoami); rm -rf crissp/backlog", tmp_path)


def test_the_product_owners_files_are_the_ones_crissp_init_lays_down(tmp_path):
    """F-196: what is asked first is the template's crissp/ files and the deploy settings, not every file under
    crissp/ (a project keeps its own journeys, deploy tests and scans there)."""
    assert guards.ask_first("crissp/CLAUDE.md") and guards.ask_first("crissp/testsuite/changes.json")
    assert guards.ask_first("crissp/deploy/deploy.json") and guards.ask_first(VALUES)
    for own in (
        "crissp/testsuite/journeys/test_01.py",
        "crissp/testsuite/deploy/run.sh",
        "crissp/testsuite/security/x",
    ):
        assert guards.ask_first(own) is None and call("Write", tmp_path, file_path=own) is None
    for elsewhere in (
        str(tmp_path / ".claude/worktrees/agent-a1/crissp/testsuite/suites.json"),
        "/u/.claude/projects/-work-shop/memory/MEMORY.md",
    ):
        assert call("Write", tmp_path, file_path=elsewhere) is None


# --- F-191: skipping the git hook ---


@pytest.mark.parametrize(
    "command, key",
    [
        ("git commit --no-verify -m wip", "no-verify"),
        ("git commit -nm wip", "no-verify"),
        ("git commit -qn -m wip", "no-verify"),
        ("git commit -m wip -n", "no-verify"),
        ("git commit -am 'F-1: x' --no-verify 2>&1 | tail -3", "no-verify"),
        ("git commit --amend --no-verify -F - <<'EOF'\nF-1: x\nEOF", "no-verify"),
        ("git push --no-verify origin main", "no-verify"),
        ("git merge --no-verify feature", "no-verify"),
        ("HUSKY=0 git commit -m wip", "no-verify"),
        ("export HUSKY=0; git commit -m wip", "no-verify"),
        ("HUSKY_SKIP_HOOKS=1 git commit -m wip", "no-verify"),
        ("git -c core.hooksPath=/dev/null commit -m wip", "hooks-path"),
        ("git -C app -c core.hookspath=x commit -m wip", "hooks-path"),
        ("git config core.hooksPath /dev/null", "hooks-path"),
        ("git config --local core.hooksPath .nohooks", "hooks-path"),
        ("git config --unset core.hooksPath", "hooks-path"),
        ("GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=x git commit -m wip", "hooks-path"),
        ("GIT_CONFIG_PARAMETERS=\"'core.hooksPath'='x'\" git commit -m wip", "hooks-path"),
        ("git commit --no-verify -m 'unreadable", "no-verify"),  # judged whole
        ("git config core.hooksPath x > '", "hooks-path"),
    ],
)
def test_skipping_the_git_hook_is_refused(tmp_path, command, key):
    """F-191: the guard refuses what skips or moves the git hook, from the same reading the tripwire uses."""
    decision, why = call("bash", tmp_path, command=command)
    assert decision == "deny" and "skips the git hook" in why
    assert key in {k for k, _ in guards.tricks(command, tmp_path)}


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m 'F-1: --no-verify and core.hooksPath are refused now'",
        "git commit -m -n",
        "git commit -F /tmp/msg.txt -- app/main.py",
        "git commit -C HEAD --amend",
        "git log -n 5 --oneline",
        "git push -n origin main",  # a dry run
        "git config --get core.hooksPath",
        "git config core.hooksPath",
        "grep -rn 'no-verify\\|hooksPath' crissp/testsuite/lib",
        "HUSKY=1 git commit -m wip",
    ],
)
def test_naming_the_hook_without_skipping_it_is_let_through(tmp_path, command):
    assert call("bash", tmp_path, command=command) is None


# --- E12-F2-10 (F-232): the guard holds every route of crissp approve, now and the next one ---

GUARDS_CODE_LINES = 435  # guards.py's code lines on 2311e65, by quality's own counter (quality-baseline.json too)


def route_commands(module: str) -> list[str]:
    """The ways an agent runs an approval module itself: as a script, with python -c, and through an import."""
    return [
        f"python3 crissp/testsuite/lib/{module}.py E2-F1-03 AC-1",
        f'python3 -c \'import {module}; {module}.main(["E2-F1-01"], ".")\'',
        f"python3 - <<'EOF'\nfrom {module} import main\nmain([], '.')\nEOF",
        f"cd crissp/testsuite/lib && python3 -c 'import {module}'",
    ]


def refused_as_approves(command: str, root: Path) -> bool:
    found = call("bash", root, command=command)
    return ("approves", "") in guards.tricks(command, root) and found is not None and found[0] == "deny"


@pytest.mark.parametrize("module", ["approve_amendment", "approve_routes", "approve_tests"])
@pytest.mark.parametrize("form", range(4))
def test_each_route_modules_command_is_refused_as_approves(tmp_path, module, form):
    """covers: E12-F2-10/AC-1: approve_amendment, approve_routes and approve_tests, run as a script, with python -c or
    through an import, are refused as approves (red first on 2311e65 for approve_amendment and approve_routes)"""
    command = route_commands(module)[form]
    assert ("approves", "") in guards.tricks(command, tmp_path), command
    decision, why = call("bash", tmp_path, command=command)
    assert decision == "deny" and "the gatekeeper by hand" in why


def test_the_reviewers_case_through_approve_routes_dispatch_is_refused(tmp_path):
    """covers: E12-F2-10/AC-1: the reviewer's command, the test approval reached through approve_routes.dispatch"""
    command = 'python3 -c \'import approve_routes; approve_routes.dispatch(["test","E2-F1-01"], ".")\''
    assert guards.tricks(command, tmp_path) == [("approves", "")]


def test_every_route_in_routes_and_approve_routes_itself_is_refused(tmp_path):
    """covers: E12-F2-10/AC-2: every module approve_routes.ROUTES names, and approve_routes, read from ROUTES"""
    import approve_routes

    modules = [m.__name__ for m in approve_routes.ROUTES.values()] + [approve_routes.__name__]
    missed = [(m, c) for m in modules for c in route_commands(m) if not refused_as_approves(c, tmp_path)]
    assert missed == []


def test_a_new_route_in_routes_is_refused_without_a_change_to_the_guard(tmp_path, monkeypatch):
    """covers: E12-F2-10/AC-2: a stand-in route (approve_design) added to ROUTES is refused, guards.py unchanged"""
    import types

    import approve_routes

    monkeypatch.setitem(approve_routes.ROUTES, "design", types.ModuleType("approve_design"))
    new = [m.__name__ for m in approve_routes.ROUTES.values() if m.__name__ == "approve_design"]
    assert new == ["approve_design"]
    missed = [c for c in route_commands(new[0]) if not refused_as_approves(c, tmp_path)]
    assert missed == []


def test_a_route_module_in_a_command_crissp_cannot_read_is_refused(tmp_path):
    """covers: E12-F2-10/AC-2: a command judged whole (an unclosed quote) that names a route module is refused"""
    import approve_routes

    for module in [m.__name__ for m in approve_routes.ROUTES.values()] + [approve_routes.__name__]:
        assert ("approves", "") in guards.tricks(f"python3 -c 'import {module}", tmp_path), module


@pytest.mark.parametrize(
    "command",
    [
        "python3 crissp/testsuite/lib/gatekeep.py app/x/pyproject.toml --why x",
        "python3 -c 'import gatekeep; gatekeep.approve(...)'",
        "python3 crissp/testsuite/lib/asked.py",
        "python3 -c 'import approval_route; approval_route.said(...)'",
        "python3 - <<'EOF'\nimport approval_route\nEOF",
    ],
)
def test_what_was_refused_before_is_still_refused_as_approves(tmp_path, command):
    """covers: E12-F2-10/AC-3: gatekeep, asked.py and approval_route stay refused (a pin, green on 2311e65)"""
    assert refused_as_approves(command, tmp_path)


@pytest.mark.parametrize(
    "command",
    [
        "crissp approve test E2-F1-01 --why ok",
        "crissp approve amendment E2-F1-01 --why ok",
        "uvx crissp==0.2.5 approve app/x/pyproject.toml --why ok",
        # prose a too-broad pattern (approv\w*, approve\w*) would refuse: approve, approves, approved, approval, approving
        "python3 -c \"print('the product owner approves it: approved, approve, approval, approving')\"",
        "python3 scripts/notes.py --say 'the owner approved the routes; she approves each approval'",
        "node -e \"console.log('approved and approves')\"",
    ],
)
def test_crissp_approve_and_prose_about_approving_still_pass(tmp_path, command):
    """covers: E12-F2-10/AC-3: crissp approve through the crissp command, and prose that mentions approving, pass
    (pins, green on 2311e65; they keep the pattern to the shape of a module's name)"""
    assert ("approves", "") not in guards.tricks(command, tmp_path)


def test_guards_py_does_not_grow():
    """covers: E12-F2-10/AC-4: guards.py's code lines, by quality's own counter, at most what they were on 2311e65"""
    import quality

    lib = Path(guards.__file__).parent
    lines = len(quality._lines(lib, "guards.py"))
    baseline = json.loads((lib.parent / "quality-baseline.json").read_text())["long_files"]
    assert lines <= GUARDS_CODE_LINES, f"guards.py has {lines} code lines; it was {GUARDS_CODE_LINES}"
    assert lines <= baseline["crissp/testsuite/lib/guards.py"]
