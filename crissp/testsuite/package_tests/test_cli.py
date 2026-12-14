"""The crissp command passes every option of a guard on to it untouched (crissp check --plan, crissp deploy --cluster,
crissp ux --shoot <walk>), for the project it is started in. Fast: the scripts are stood in, nothing is run."""

import io
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from crissp import cli


@pytest.fixture
def ran(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(cli, "run_script", lambda root, name, argv, env: calls.append((root, name, argv)) or 0)
    monkeypatch.chdir(tmp_path)
    return calls


@pytest.mark.parametrize(
    "argv, script, passed",
    [
        (["check", "--plan"], "check.sh", ["--plan"]),
        (["check"], "check.sh", []),
        (["check-all"], "check-all.sh", []),
        (["deploy", "--cluster-plan"], "deploy.sh", ["--cluster-plan"]),
        (["deploy", "--cluster"], "deploy.sh", ["--cluster"]),
        (["ux", "--shoot", "first-visit"], "ux.sh", ["--shoot", "first-visit"]),
        (["ux", "--propose", "first-visit", "the cart first"], "ux.sh", ["--propose", "first-visit", "the cart first"]),
        (["dashboard"], "test.sh", ["--dashboard"]),
        (["secure"], "test.sh", ["--secure"]),  # E12-F2-07: the passkey's page
    ],
)
def test_a_guards_options_pass_through(ran, argv, script, passed, tmp_path):
    assert cli.main(argv, env={}) == 0
    assert ran == [(tmp_path.resolve(), script, passed)]


def test_root_before_the_command_still_names_the_project(ran, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    assert cli.main(["--root", str(other), "check", "--plan"], env={}) == 0
    assert ran == [(other.resolve(), "check.sh", ["--plan"])]


def test_an_unknown_command_is_refused(ran, capsys):
    with pytest.raises(SystemExit):
        cli.main(["launch"], env={})
    assert ran == []


def test_the_engine_is_told_it_runs_as_the_crissp_command(tmp_path):
    """So the guards say `crissp check-all`, not a script path the project does not have (F-04)."""
    env = cli.engine_env(tmp_path, {"PATH": "/usr/bin"})
    assert env["CRISSP_COMMAND"] == "crissp" and env["CRISSP_ROOT"] == str(tmp_path)
    assert env["CRISSP_VERSION"] == cli.__version__  # F-20: repair moves the .mcp.json pin to this crissp
    assert env["CRISSP_PYTHON"] == sys.executable  # F-186: the engine's helpers run on crissp's own Python


@pytest.mark.parametrize(
    "argv, passed",
    [
        (["repair"], []),
        (["repair", "--yes"], ["--yes"]),
        (["repair", "\u2014yes"], ["--yes"]),
        (["repair", "\u2013yes"], ["--yes"]),
    ],
)
def test_repair_runs_the_engines_repair_for_the_project(monkeypatch, tmp_path, argv, passed):
    calls = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda cmd, cwd, env, check: (
            calls.append((cmd, cwd, env["CRISSP_ROOT"], check)) or type("Done", (), {"returncode": 1})()
        ),
    )
    monkeypatch.chdir(tmp_path)
    assert cli.main(argv, env={}) == 1
    ((cmd, cwd, root, check),) = calls
    assert check is False  # its exit code is the answer, not an exception
    assert cmd[1:] == [str(cli.ENGINE / "testsuite" / "lib" / "repair.py"), *passed] and str(cwd) == root == str(
        tmp_path.resolve()
    )


def test_init_onboards_vibe_when_a_vibe_home_exists(tmp_path, monkeypatch):
    """F-24 / E5-F1-01: init writes .vibe/config.toml (pinning this crissp) and trusts the folder in VIBE_HOME."""
    project = tmp_path / "proj"
    project.mkdir()
    vibe = tmp_path / "vibe-home"
    vibe.mkdir()
    monkeypatch.chdir(project)
    env = {"VIBE_HOME": str(vibe)}
    assert cli.main(["init", "--yes", "--no-git", "--product", "Example"], env=env) == 0
    config = (project / ".vibe" / "config.toml").read_text()
    assert 'name = "crissp"' in config and "uvx" in config and f"crissp=={cli.__version__}" in config
    db = (vibe / "trusted_folders.toml").read_text()
    assert "trusted = [" in db and f'"{project.resolve()}"' in db
    # a second init keeps the project's own config and never duplicates the trust entry
    (project / ".vibe" / "config.toml").write_text("# ours\n")
    assert cli.main(["init", "--yes", "--no-git"], env=env) == 0
    assert (project / ".vibe" / "config.toml").read_text() == "# ours\n"
    assert (vibe / "trusted_folders.toml").read_text().count(f'"{project.resolve()}"') == 1


def test_init_writes_the_vibe_config_and_says_so_when_vibe_is_not_installed(tmp_path, monkeypatch, capsys):
    """F-24: no Vibe home (VIBE_HOME or ~/.vibe missing): the config is still written, the skip is said."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    missing = tmp_path / "no-vibe-home"
    assert cli.main(["init", "--yes", "--no-git"], env={"VIBE_HOME": str(missing)}) == 0
    assert (project / ".vibe" / "config.toml").is_file()
    assert not missing.exists()
    assert "Vibe" in capsys.readouterr().out


def test_init_detects_the_system_and_whether_vibe_is_installed(tmp_path, monkeypatch, capsys):
    """F-25 / E5-F1-02: one line says the system, whether vibe was found, and what the onboarding did."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    home = tmp_path / "vibe-home"
    home.mkdir()
    monkeypatch.setattr(cli.shutil, "which", lambda name: f"/usr/bin/{name}" if name == "vibe" else None)
    env = {"VIBE_HOME": str(home)}
    assert cli.main(["init", "--yes", "--no-git"], env=env) == 0
    out = capsys.readouterr().out
    assert f"Vibe on {cli.system()}" in out and "trusted" in out
    assert f'"{project.resolve()}"' in (home / "trusted_folders.toml").read_text()
    # vibe on PATH but never run (no Vibe home yet): said, not trusted
    env = {"VIBE_HOME": str(tmp_path / "no-home")}
    assert cli.main(["init", "--yes", "--no-git"], env=env) == 0
    out = capsys.readouterr().out
    assert "start vibe once" in out and not (tmp_path / "no-home").exists()
    # no vibe at all
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    assert cli.main(["init", "--yes", "--no-git"], env=env) == 0
    assert "not installed" in capsys.readouterr().out


def test_system_names_each_platform(monkeypatch):
    """F-25: Windows, macOS and Linux each name themselves."""
    monkeypatch.setattr(cli.os, "name", "nt")
    monkeypatch.setattr(cli.sys, "platform", "win32")
    assert cli.system() == "Windows"
    monkeypatch.setattr(cli.os, "name", "posix")
    monkeypatch.setattr(cli.sys, "platform", "darwin")
    assert cli.system() == "macOS"
    monkeypatch.setattr(cli.sys, "platform", "linux")
    assert cli.system() == "Linux"


def test_init_trusts_through_the_engines_vibe_module(tmp_path, monkeypatch):
    """F-26: init and repair share one trust function (the engine's lib/vibe.py), so a Windows path is added once
    and a one-line list stays valid TOML from init too."""
    assert Path(cli.vibe.__file__) == cli.ENGINE / "testsuite" / "lib" / "vibe.py"
    home = tmp_path / "vibe-home"
    home.mkdir()
    (home / "trusted_folders.toml").write_text('trusted = ["/a"]\n')
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    for _ in range(2):
        assert cli.main(["init", "--yes", "--no-git"], env={"VIBE_HOME": str(home)}) == 0
    assert tomllib.loads((home / "trusted_folders.toml").read_text()) == {
        "trusted": ["/a", str(project.resolve())],
        "untrusted": [],
    }


def test_init_asks_before_trusting_the_folder_in_vibe(tmp_path, capsys):
    """F-28: trusting is the decision Vibe's own prompt is for: without --yes init asks (no: nothing in Vibe's file,
    and it says how to trust later), and when it trusts it says how to undo it."""
    home = tmp_path / "vibe-home"
    home.mkdir()
    project = tmp_path / "proj"
    project.mkdir()
    args = cli.parser().parse_args(["init", "--no-git"])
    asked = []
    answers = iter(["y", "n"])
    assert cli.init(project, args, {"VIBE_HOME": str(home)}, ask=lambda q: asked.append(q) or next(answers)) == 0
    assert "Trust" in asked[1] and str(home / "trusted_folders.toml") in asked[1]
    assert not (home / "trusted_folders.toml").exists()
    assert "not trusted" in capsys.readouterr().out
    answers = iter(["y", ""])  # Enter says yes
    assert cli.init(project, args, {"VIBE_HOME": str(home)}, ask=lambda q: next(answers)) == 0
    assert str(project) in (home / "trusted_folders.toml").read_text() and "to undo" in capsys.readouterr().out
    answers = iter(["y"])  # already trusted: not asked again
    assert cli.init(project, args, {"VIBE_HOME": str(home)}, ask=lambda q: next(answers)) == 0
    assert "already trusts" in capsys.readouterr().out


def test_the_vibe_config_names_this_folder_and_stays_out_of_git(tmp_path, monkeypatch):
    """F-100 (was F-29): .vibe/config.toml names this machine's folder (cwd, CRISSP_ROOT) and uvx by its full path,
    so Vibe's desktop app finds the server and the project; it is no file to share, so all of .vibe/ stays out of
    git and each clone's crissp repair --yes writes its own."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    (project / ".vibe" / "cache.json").write_text("{}")
    server = tomllib.loads((project / ".vibe" / "config.toml").read_text())["mcp_servers"][0]
    assert server["cwd"] == str(project.resolve())
    steady = cli.vibe.steady(os.environ["PATH"])  # F-170: never uv's cache folders, which uv removes
    assert server["env"] == {"CRISSP_ROOT": str(project.resolve()), "PATH": steady}  # F-107
    assert server["args"] == [f"crissp=={cli.__version__}", "mcp"]

    def ignored(rel: str) -> bool:
        return subprocess.run(["git", "-C", str(project), "check-ignore", "-q", rel], check=False).returncode == 0

    assert ignored(".vibe/config.toml") and ignored(".vibe/cache.json")


def test_init_on_windows_says_the_guards_run_in_wsl(tmp_path, monkeypatch, capsys):
    """F-25 / F-14: on native Windows init says the system, that the bash guards run inside WSL 2, and still
    onboards Vibe."""
    monkeypatch.setattr(cli, "system", lambda: "Windows")
    monkeypatch.setattr(cli, "windows", lambda: True)
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes", "--no-git"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    out = capsys.readouterr().out
    assert "Vibe on Windows" in out and "WSL 2" in out


def test_a_dash_a_chat_or_word_processor_made_long_still_is_an_option(ran, tmp_path):
    """F-22: Teams, Outlook and Word turn -- into an em or en dash; crissp reads a leading one as --."""
    assert cli.main(["check", "—plan"], env={}) == 0
    assert cli.main(["ux", "–shoot", "first—visit"], env={}) == 0
    assert ran == [
        (tmp_path.resolve(), "check.sh", ["--plan"]),
        (tmp_path.resolve(), "ux.sh", ["--shoot", "first—visit"]),
    ]


def test_init_makes_the_lint_hook_and_turns_it_on(tmp_path, monkeypatch, capsys):
    """F-50: init writes .githooks/pre-commit (executable) and sets core.hooksPath, so git lints before every commit."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    hook = project / ".githooks" / "pre-commit"
    assert hook.read_bytes() == (cli.TEMPLATE / "githooks" / "pre-commit").read_bytes() and hook.stat().st_mode & 0o111
    path = subprocess.run(
        ["git", "-C", str(project), "config", "core.hooksPath"], capture_output=True, text=True, check=False
    ).stdout.strip()
    assert path == ".githooks" and "git hook: on" in capsys.readouterr().out


def test_init_never_switches_off_hooks_a_repository_already_has(tmp_path, monkeypatch, capsys):
    project = tmp_path / "proj"
    project.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    (project / ".git" / "hooks" / "pre-commit").write_text("#!/bin/sh\n")
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    path = subprocess.run(
        ["git", "-C", str(project), "config", "core.hooksPath"], capture_output=True, text=True, check=False
    ).stdout.strip()
    assert path == "" and "switch them off" in capsys.readouterr().out
    assert (project / ".githooks" / "pre-commit").is_file()  # made, for when they move their hooks there


def test_init_without_git_makes_the_hook_file_only(tmp_path, monkeypatch, capsys):
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes", "--no-git"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    assert (project / ".githooks" / "pre-commit").is_file() and "git hook: no git repository" in capsys.readouterr().out


def test_hook_runs_the_engines_hook_for_the_project(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda cmd, cwd, env, check: (
            calls.append((cmd, cwd, env["CRISSP_ROOT"])) or type("Done", (), {"returncode": 1})()
        ),
    )
    monkeypatch.chdir(tmp_path)
    assert cli.main(["hook"], env={}) == 1
    ((cmd, cwd, root),) = calls
    assert cmd[1:] == [str(cli.ENGINE / "testsuite" / "lib" / "hook.py")] and str(cwd) == root == str(
        tmp_path.resolve()
    )


def test_init_gives_an_agent_its_first_moves_and_the_crissp_skill(tmp_path, monkeypatch):
    """F-110/F-111: a project crissp brings in starts with the root AGENTS.md's first moves and the crissp skill."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    assert "`brief`" in (project / "AGENTS.md").read_text()
    assert (project / ".agents/skills/crissp/SKILL.md").read_text().startswith("---\nname: crissp\n")


def test_init_over_a_project_brought_in_earlier_adds_the_new_steps(tmp_path, monkeypatch, capsys):
    """F-145: init keeps suites.json, and adds the steps (quality, licenses, dast) a newer crissp brings."""
    project = tmp_path / "proj"
    suites = project / "crissp" / "testsuite" / "suites.json"
    suites.parent.mkdir(parents=True)
    suites.write_text('{"steps": [{"key": "api", "run": "x"}]}\n')
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    data = __import__("json").loads(suites.read_text())
    assert [s["key"] for s in data["steps"]] == ["api", "quality", "licenses", "dast"]
    assert "suites.json (steps added: quality, licenses, dast)" in capsys.readouterr().out
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    assert "steps added" not in capsys.readouterr().out


@pytest.mark.parametrize("text", ["{not json", "[]", '{"steps": {}}'])
def test_init_leaves_a_suites_json_it_cannot_read_as_it_is(tmp_path, monkeypatch, text):
    project = tmp_path / "proj"
    suites = project / "crissp" / "testsuite" / "suites.json"
    suites.parent.mkdir(parents=True)
    suites.write_text(text)
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    assert suites.read_text() == text


def test_mcp_runs_the_engines_server_isolated_for_the_project(monkeypatch, tmp_path):
    calls = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda cmd, cwd, env, check: (
            calls.append((cmd, str(cwd), env["CRISSP_ROOT"])) or type("Done", (), {"returncode": 0})()
        ),
    )
    monkeypatch.chdir(tmp_path)
    assert cli.main(["mcp"], env={}) == 0
    here = str(tmp_path.resolve())
    assert calls == [([sys.executable, "-I", str(cli.ENGINE / "tool" / "server.py")], here, here)]


def test_lint_baseline_writes_every_frontend_s_lint_baseline_with_no_paths(monkeypatch, tmp_path):
    """F-155: `crissp lint --baseline` runs the engine's lint_start.py --redo for the project."""
    calls = []
    monkeypatch.setattr(
        cli.subprocess,
        "run",
        lambda cmd, cwd, env, check: calls.append((cmd, env["CRISSP_ROOT"])) or type("Done", (), {"returncode": 0})(),
    )
    monkeypatch.chdir(tmp_path)
    assert cli.main(["lint", "--baseline"], env={}) == 0
    assert calls == [
        ([sys.executable, str(cli.ENGINE / "testsuite/lib/lint_start.py"), "--redo"], str(tmp_path.resolve()))
    ]
    with pytest.raises(SystemExit):
        cli.main(["lint"], env={})  # --baseline is what it does


def test_init_over_a_project_with_a_frontend_writes_its_lint_baseline(tmp_path, monkeypatch, capsys):
    """F-155: init in a folder that already has a frontend writes its lint baseline, so the lint is green at once."""
    project = tmp_path / "shop"
    (project / "app/frontend").mkdir(parents=True)
    (project / "app/frontend/package.json").write_text("{}")
    started = []
    monkeypatch.setattr(cli.lint_start, "start", lambda root, env: started.append((root, env["CRISSP_ROOT"])) or 0)
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"HOME": str(tmp_path)}) == 0
    assert started == [(project.resolve(), str(project.resolve()))]
    assert "made  crissp/testsuite/lint-baseline.json" in capsys.readouterr().out


class Tty(io.StringIO):
    def isatty(self):
        return True


def test_pypi_is_asked_only_at_a_terminal_and_never_offline(monkeypatch, tmp_path):
    """F-170: the newest crissp is asked for a person at a terminal (a hook, a test or Claude's run never waits)."""
    assert cli.asks_pypi({}, Tty()) and not cli.asks_pypi({"CRISSP_OFFLINE": "1"}, Tty())
    assert not cli.asks_pypi({}, io.StringIO()) and not cli.asks_pypi({}, object())
    monkeypatch.setattr(cli.pin, "latest", lambda env: "999.0")
    monkeypatch.setattr(cli, "__version__", "0.2.2")  # a checkout never installed is 0+unknown: nothing to compare
    err = Tty()
    cli.say_versions(tmp_path, {}, err)
    assert f"crissp 999.0 is the newest on PyPI; this is {cli.__version__}" in err.getvalue()
    quiet = io.StringIO()
    cli.say_versions(tmp_path, {}, quiet)
    assert quiet.getvalue() == ""


def test_every_command_says_when_another_crissp_is_pinned(ran, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(cli, "__version__", "0.2.2")
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"crissp": {"args": ["crissp==0.0.1", "mcp"]}}}))
    assert cli.main(["check"], env={}) == 0
    assert "this project pins crissp==0.0.1" in capsys.readouterr().err
    assert cli.main(["--version"], env={}) == 0
    out = capsys.readouterr()
    assert out.out == f"crissp {cli.__version__}\n" and "!! crissp:" in out.err
    assert cli.main(["version"], env={"CRISSP_OFFLINE": "1"}) == 0
    assert "project pin: crissp==0.0.1" in capsys.readouterr().out


def test_version_asks_pypi_unless_offline(ran, monkeypatch, capsys):
    monkeypatch.setattr(cli.pin, "latest", lambda env: "999.0")
    assert cli.main(["version"], env={}) == 0
    assert "newest on PyPI: 999.0" in capsys.readouterr().out


def test_init_names_the_products_python_and_puts_the_guards_in_place(tmp_path, monkeypatch, capsys):
    """F-173 and F-175: --python is the project's one Python; the agents' own tools get crissp's guard."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes", "--python", "3.15"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    assert json.loads((project / "crissp/testsuite/suites.json").read_text())["python"] == "3.15"
    assert "guard" in (project / ".vibe/hooks.toml").read_text()
    settings = json.loads((project / ".claude/settings.json").read_text())
    assert "Edit(crissp/backlog/**)" in settings["permissions"]["deny"]
    assert "practices --claude session_start" in json.dumps(settings["hooks"]["SessionStart"])  # E11-F4-03
    assert ".claude/settings.json (crissp's guard for Claude Code)" in capsys.readouterr().out


def test_init_without_python_starts_on_the_newest_not_on_the_one_uvx_picked(tmp_path, monkeypatch):
    """uvx runs crissp on the oldest Python that fits (3.12): a fresh project got that as its one Python."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    assert json.loads((project / "crissp/testsuite/suites.json").read_text())["python"] == "3.15"


def test_the_guard_files_keep_the_projects_own(tmp_path):
    (tmp_path / ".claude").mkdir()
    (tmp_path / ".claude/settings.json").write_text('{"permissions": {"allow": ["Bash(ls)"]}}')
    (tmp_path / ".vibe").mkdir()
    (tmp_path / ".vibe/hooks.toml").write_text("# mine\n")
    assert cli.guard_files(tmp_path) == [".claude/settings.json (crissp's guard for Claude Code)"]
    assert (tmp_path / ".vibe/hooks.toml").read_text() == "# mine\n"
    assert json.loads((tmp_path / ".claude/settings.json").read_text())["permissions"]["allow"] == ["Bash(ls)"]
    assert cli.guard_files(tmp_path) == []  # in place: nothing again
    (tmp_path / ".claude/settings.json").write_text("not json")
    assert cli.guard_files(tmp_path) == [] and (tmp_path / ".claude/settings.json").read_text() == "not json"


def test_the_guard_refuses_an_agents_write_into_what_crissp_owns(tmp_path):
    """F-175: Claude Code's PreToolUse and Vibe's pre_tool hook, the same answer; a call it cannot read passes."""
    (tmp_path / "crissp/backlog").mkdir(parents=True)
    write = {"file_path": str(tmp_path / "crissp/backlog/FINDINGS.md"), "content": "x"}
    out = io.StringIO()
    claude = {"hook_event_name": "PreToolUse", "tool_name": "Write", "tool_input": write, "cwd": str(tmp_path)}
    assert cli.guard(tmp_path, io.StringIO(json.dumps(claude)), out) == 0
    said = json.loads(out.getvalue())["hookSpecificOutput"]
    assert said["permissionDecision"] == "deny" and "finding" in said["permissionDecisionReason"]
    out = io.StringIO()
    vibe_call = {"hook_event_name": "pre_tool", "tool_name": "write_file", "tool_input": {"path": write["file_path"]}}
    assert cli.guard(tmp_path, io.StringIO(json.dumps(vibe_call)), out) == 0
    assert json.loads(out.getvalue())["decision"] == "deny"
    for text in ("not json", "[1]", ""):
        out = io.StringIO()
        assert cli.guard(tmp_path, io.StringIO(text), out) == 0 and out.getvalue() == ""


def test_approve_runs_the_gatekeeper_with_its_arguments_untouched(tmp_path, monkeypatch):
    """F-176: crissp approve <file> --why "..." is the gatekeeper's, with the product owner's own yes."""
    seen = []
    monkeypatch.setattr(
        cli.subprocess, "run", lambda cmd, **kw: seen.append((cmd, kw)) or subprocess.CompletedProcess(cmd, 0)
    )
    assert cli.main(["--root", str(tmp_path), "approve", "pyproject.toml", "--why", "ruff 0.17"], env={}) == 0
    cmd, kw = seen[0]
    assert cmd[1].endswith("gatekeep.py") and cmd[2:] == ["pyproject.toml", "--why", "ruff 0.17"]
    assert kw["cwd"] == tmp_path.resolve()


def test_tripwire_runs_the_engine_s_closer_with_its_arguments_untouched(tmp_path, monkeypatch):
    """E6-F7-02: crissp tripwire --seen closes the hits the product owner has seen."""
    seen = []
    monkeypatch.setattr(
        cli.subprocess, "run", lambda cmd, **kw: seen.append((cmd, kw)) or subprocess.CompletedProcess(cmd, 0)
    )
    assert cli.main(["--root", str(tmp_path), "tripwire", "--seen", "--why", "dealt with"], env={}) == 0
    cmd, kw = seen[0]
    assert cmd[1].endswith("tripwire_seen.py") and cmd[2:] == ["--seen", "--why", "dealt with"]
    assert kw["cwd"] == tmp_path.resolve()


def test_practices_runs_the_engine_s_practices_with_its_arguments_untouched(tmp_path, monkeypatch):
    """E11-F4-03: the agents' hooks call crissp practices --claude|--vibe <event>; the payload stays on stdin."""
    seen = []
    monkeypatch.setattr(
        cli.subprocess, "run", lambda cmd, **kw: seen.append((cmd, kw)) or subprocess.CompletedProcess(cmd, 0)
    )
    assert cli.main(["--root", str(tmp_path), "practices", "--claude", "session_start"], env={}) == 0
    cmd, kw = seen[0]
    assert cmd[1].endswith("practices.py") and cmd[2:] == ["--claude", "session_start"]
    assert kw["cwd"] == tmp_path.resolve() and "stdin" not in kw  # the hook's payload reaches it


def test_init_with_a_signed_baseline_lets_the_scaffolds_first_commit_through(tmp_path, monkeypatch, capsys):
    """F-203: a platform's scaffold writes its template's gate files, then crissp init --baseline <token> --trust
    <via>=<key>: the first commit passes crissp's hook; an unsigned baseline is refused and nothing is recorded."""
    import base64

    keeper = cli.gatekeep
    seed = bytes(range(32))
    key = base64.b64encode(keeper.signed.public_key(seed)).decode()
    project = tmp_path / "webshop"
    for rel, text in {"app/backend/pyproject.toml": "[tool.ruff]\n", "app/frontend/tsconfig.json": "{}\n"}.items():
        (project / rel).parent.mkdir(parents=True, exist_ok=True)
        (project / rel).write_text(text)
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    files = {rel: keeper.sha(data) for rel, data in keeper.gate_files(project).items()}
    payload = {"at": "2026-12-09T10:00:00+00:00", "baseline": "webshop", "by": "Ann <ann@example.org>", "files": files}
    token = tmp_path / "baseline.token"
    token.write_text(keeper.signed.make(payload | {"via": "DevOS"}, seed))
    monkeypatch.chdir(project)
    env = {"VIBE_HOME": str(tmp_path / "no-home")}
    unsigned = tmp_path / "unsigned.token"
    unsigned.write_text(json.dumps(payload | {"via": "DevOS"}))
    trust = f"DevOS={key}"
    assert cli.main(["init", "--yes", "--baseline", str(unsigned), "--trust", trust], env=env) == 2
    assert "not signed by the key" in capsys.readouterr().out and not (project / keeper.APPROVALS).exists()
    assert cli.main(["init", "--yes", "--baseline", str(tmp_path / "none"), "--trust", trust], env=env) == 2
    assert "--baseline:" in capsys.readouterr().out
    assert cli.main(["init", "--yes", "--baseline", str(token), "--trust", trust], env=env) == 0
    assert "baseline: app/backend/pyproject.toml" in capsys.readouterr().out
    assert keeper.trusted(project) == [("DevOS", key)]
    subprocess.run(["git", "-C", str(project), "add", "-A"], check=True)
    assert keeper.check(project, keeper.staged(project)) == []


def test_trust_is_a_platform_and_its_key():
    assert cli.trust("DevOS=AbC+/0==") == ("DevOS", "AbC+/0==")  # the key's own "=" stays
    for bad in ("DevOS", "=key", "DevOS=", " = "):
        with pytest.raises(cli.argparse.ArgumentTypeError):
            cli.trust(bad)


def test_init_lays_down_the_engineering_standard(tmp_path, monkeypatch):
    """E12-F1-05 (D-08): crissp ships the standard to every project, like CRISSP.md."""
    project = tmp_path / "proj"
    project.mkdir()
    monkeypatch.chdir(project)
    assert cli.main(["init", "--yes"], env={"VIBE_HOME": str(tmp_path / "no-home")}) == 0
    engine = cli.ENGINE / "standards"
    shipped = sorted(str(p.relative_to(engine)) for p in engine.rglob("*") if p.is_file())
    assert "00-principles.md" in shipped and "thresholds.toml" in shipped and "templates/adr.md" in shipped
    for rel in shipped:
        assert (project / "crissp/standards" / rel).read_bytes() == (engine / rel).read_bytes(), rel
