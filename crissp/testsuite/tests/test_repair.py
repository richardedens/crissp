"""crissp repair (F-10, D-02): what a project brought in before the default layout has out of place is shown, and put
in place only with --yes; it never deletes, never overwrites, never touches the backlog and never commits."""

import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "crissp" / "testsuite" / "lib"))
import repair
import repair_agents
import repair_git
import repair_kit
import repair_standards

OLD_STEPS = [
    {"key": "unit", "label": "Unit tests", "dir": ".", "run": "covered tests", "gate": True, "sources": ["src"]},
    {"key": "lint", "label": "Lint", "dir": ".", "run": "py -m ruff check --no-cache .", "seconds": 3},
]
OLD_AGREEMENT = (
    "ask the crissp tools (`brief`, `backlog`; `crissp/tool`, registered\nin `.mcp.json`) instead of reading "
    "the backlog files"
)


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def keys(root: Path) -> list[str]:
    return [r.key for r in repair.find(root)]


def bring_in(root: Path) -> None:
    """Everything crissp init makes in crissp/ (filled in), the framework's text and its ignore rules."""
    for src in (repair.TEMPLATE / "crissp").rglob("*"):
        if src.is_file():
            write(
                root / "crissp" / src.relative_to(repair.TEMPLATE / "crissp"),
                src.read_text().replace("{{PRODUCT}}", "x").replace("{{PYTHON}}", "3.15"),
            )
    write(root / "crissp/CRISSP.md", (repair.ENGINE / "CRISSP.md").read_text())
    shutil.copytree(repair.ENGINE / "standards", root / "crissp/standards", dirs_exist_ok=True)  # E12-F1-05
    write(root / repair.SKILL, (repair.TEMPLATE / "agents/skills/crissp/SKILL.md").read_text())
    write(root / ".gitignore", (repair.TEMPLATE / "gitignore.crissp").read_text())
    write(root / ".githooks/pre-commit", (repair.TEMPLATE / "githooks/pre-commit").read_text())
    (root / ".githooks/pre-commit").chmod(0o755)


def git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.org",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.org",
            "HOME": str(root),
            "PATH": "/usr/bin:/bin",
        },
    )


@pytest.fixture
def old(tmp_path) -> Path:
    """A project as the template made it before D-02, with what a first session then did."""
    root = tmp_path / "shop"
    write(
        root / "crissp/testsuite/suites.json",
        json.dumps(
            {
                "product": "shop",
                "steps": OLD_STEPS,
                "paths": [
                    {"match": "src/", "steps": ["unit", "lint"]},
                    {"match": "tests/", "steps": ["unit"]},
                    {"match": "docs/api/", "steps": ["lint"]},
                ],
                "shared": [{"match": "*/Dockerfile", "why": "what goes into an image"}],
                "notes": ["notes/"],
            }
        ),
    )
    write(root / "crissp/uxsuite/team.json", json.dumps({"product": "shop", "url": "http://127.0.0.1:5173"}))
    write(root / "crissp/uxsuite/walks/first-visit.json", "{}")
    write(root / "crissp/uxsuite/prototype/index.html", "<!doctype html>")
    write(root / "crissp/uxsuite/notes.txt", "ideas")
    write(
        root / "crissp/deploy/deploy.json",
        json.dumps({"compose": {"url": "http://127.0.0.1:{port}", "port": {"setting": "APP_PORT", "default": 9090}}}),
    )
    write(root / "crissp/CLAUDE.md", f"# shop\n\nWhere the work stands: {OLD_AGREEMENT}.\n")
    write(root / "crissp/backlog/FINDINGS.md", "| F-01 | here | kept as it is | E1 |\n")
    return root


def test_it_shows_what_is_out_of_place_and_changes_nothing_without_yes(old, capsys):
    before = {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
    assert repair.main([], {"CRISSP_ROOT": str(old)}) == 1
    out = capsys.readouterr().out
    assert {p: p.read_bytes() for p in old.rglob("*") if p.is_file()} == before
    for key in ("steps", "ux-url", "ux-extra", "agreement"):
        assert f"  {key} " in out, key
    assert (
        "crissp/uxsuite/prototype → docs/ux/prototype" in out and "crissp/uxsuite/notes.txt → docs/ux/notes.txt" in out
    )
    assert "http://127.0.0.1:5173 → http://127.0.0.1:9090" in out
    assert "Needs you:" in out and "no commit yet" in out and "no docker-compose.yml" in out
    assert out.rstrip().endswith("crissp repair --yes puts them in place. Nothing is committed.")


def test_yes_puts_everything_in_place_and_keeps_what_the_project_wrote(old, capsys):
    assert repair.main(["--yes"], {"CRISSP_ROOT": str(old)}) == 0
    out = capsys.readouterr().out
    assert "Repaired 12" in out and "Review the diff and commit when you are happy." in out  # E12-F1-05: the standard
    conf = json.loads((old / "crissp/testsuite/suites.json").read_text())
    template = json.loads((repair.TEMPLATE / "crissp/testsuite/suites.json").read_text())
    assert conf["steps"] == template["steps"]
    assert [r["match"] for r in conf["paths"]] == ["app/backend/", "app/frontend/", "docs/api/"]  # its own rule kept
    assert conf["shared"][0]["match"] == "*/Dockerfile" and "docker-compose.yml" in [
        r["match"] for r in conf["shared"]
    ]  # its own shared ground first, the template's added once
    assert conf["product"] == "shop" and conf["notes"] == ["notes/"]
    assert json.loads((old / "crissp/uxsuite/team.json").read_text()) == {
        "product": "shop",
        "url": "http://127.0.0.1:9090",
    }
    assert (old / "docs/ux/prototype/index.html").read_text() == "<!doctype html>"
    assert (old / "docs/ux/notes.txt").read_text() == "ideas" and not (old / "crissp/uxsuite/prototype").exists()
    assert (old / "crissp/uxsuite/walks/first-visit.json").is_file()  # its configuration stays
    agreement = (old / "crissp/CLAUDE.md").read_text()
    assert "`crissp/tool`" not in agreement and "the crissp MCP server, registered\nin `.mcp.json`" in agreement
    assert repair.SESSIONS in agreement  # F-21: both repairs of the agreement land, the tool's first
    assert repair.STAGES in agreement  # F-130
    assert (old / "crissp/backlog/FINDINGS.md").read_text() == "| F-01 | here | kept as it is | E1 |\n"
    # the crissp/ folder: what the template has and it lacked is made, filled in; the framework's text is this crissp's
    assert (old / "crissp/uxsuite/.gitignore").read_text() == (
        repair.TEMPLATE / "crissp/uxsuite/.gitignore"
    ).read_text()
    assert "{{PRODUCT}}" not in (old / "crissp/uxsuite/README.md").read_text()
    assert "shop" in (old / "crissp/uxsuite/README.md").read_text()
    assert (old / "crissp/CRISSP.md").read_text() == (repair.ENGINE / "CRISSP.md").read_text()
    assert "crissp/uxsuite/results/" in (old / ".gitignore").read_text().splitlines()
    assert repair.main([], {"CRISSP_ROOT": str(old)}) == 1  # what needs a person is still said
    again = capsys.readouterr().out
    assert "nothing out of place." in again and "Needs you:" in again


def test_a_project_in_place_hears_nothing_out_of_place(tmp_path, capsys):
    root = tmp_path / "fine"
    bring_in(root)
    write(root / "docker-compose.yml", "services: {}\n")
    git(root, "init", "-q")
    git(root, "config", "core.hooksPath", ".githooks")  # F-50: as crissp init leaves it
    git(root, "add", "-A")
    git(root, "commit", "-q", "--no-verify", "-m", "start")
    assert repair.main([], {"CRISSP_ROOT": str(root)}) == 0
    assert capsys.readouterr().out == "crissp repair: nothing out of place.\n"


def test_steps_of_its_own_and_a_vite_dev_server_are_left_alone(tmp_path):
    root = tmp_path / "own"
    write(root / "crissp/testsuite/suites.json", json.dumps({"steps": [{"key": "api", "label": "A", "run": "x"}]}))
    write(root / "crissp/uxsuite/team.json", json.dumps({"url": "http://127.0.0.1:5173"}))
    write(root / "app/frontend/vite.config.ts", "export default {}\n")
    assert "steps" not in keys(root) and "ux-url" not in keys(root)


def test_old_steps_stay_while_src_is_really_there_and_an_empty_list_gets_the_default(tmp_path):
    root = tmp_path / "src-project"
    write(root / "crissp/testsuite/suites.json", json.dumps({"steps": OLD_STEPS}))
    write(root / "src/a.py", "x = 1\n")
    assert "steps" not in keys(root)
    write(root / "crissp/testsuite/suites.json", json.dumps({"steps": []}))
    fix = next(r for r in repair.find(root) if r.key == "steps")
    assert "no steps" in fix.what
    fix.do()
    template = json.loads((repair.TEMPLATE / repair.SUITES).read_text())["steps"]
    assert json.loads((root / "crissp/testsuite/suites.json").read_text())["steps"] == template


def test_no_configuration_and_broken_json_are_not_repaired(tmp_path):
    root = tmp_path / "bare"
    root.mkdir()
    assert repair.find(root) == []
    write(root / "crissp/testsuite/suites.json", "{not json")
    write(root / "crissp/uxsuite/team.json", "[]")
    assert "steps" not in keys(root) and "ux-url" not in keys(root)


def test_without_deploy_settings_the_stack_is_the_default_port(tmp_path):
    root = tmp_path / "nodeploy"
    write(root / "crissp/uxsuite/team.json", json.dumps({"url": "http://127.0.0.1:5173"}))
    url = {r.key: r.what for r in repair.find(root)}["ux-url"]
    assert "→ http://127.0.0.1:8080" in url
    write(root / "crissp/deploy/deploy.json", "{}")
    assert "→ http://127.0.0.1:8080" in {r.key: r.what for r in repair.find(root)}["ux-url"]


def test_a_move_never_overwrites_it_says_so_instead(old):
    write(old / "docs/ux/prototype/index.html", "theirs")
    fixes = {r.key: r for r in repair.find(old)}
    assert [p.name for p in fixes["ux-extra"].moves] == ["notes.txt"]  # only what has a free place
    assert any("docs/ux/prototype is already there" in n for n in repair.needs(old))
    fixes["ux-extra"].do()
    assert (old / "docs/ux/prototype/index.html").read_text() == "theirs"
    assert (old / "crissp/uxsuite/prototype/index.html").is_file()


def test_the_team_s_and_the_rules_files_are_the_ux_suite_s_own(old):
    """E7-F1-01 / E7-F2-01: personas/ and rules/ are the UX suite's configuration, never moved out as extras."""
    write(old / "crissp/uxsuite/personas/sam.md", "---\nname: Sam\n---\nx\n")
    write(old / "crissp/uxsuite/rules/plain-words.md", "---\ntitle: Plain words\n---\nx\n")
    moves = [p.name for p in {r.key: r for r in repair.find(old)}["ux-extra"].moves]
    assert "personas" not in moves and "rules" not in moves


def test_the_frameworks_own_repository_keeps_its_engine_in_crissp_uxsuite(tmp_path, monkeypatch):
    monkeypatch.setattr(repair_kit, "ENGINE", tmp_path / "eng" / "crissp")
    write(tmp_path / "eng/crissp/uxsuite/ux_team.py", "")
    write(tmp_path / "eng/crissp/uxsuite/team.json", json.dumps({"url": "http://127.0.0.1:8766"}))
    assert repair.find(tmp_path / "eng") == []


def test_the_root_is_crissp_root_else_the_current_directory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert repair.main([], {}) == 1  # an empty folder: no commit, no compose file
    assert "Needs you:" in capsys.readouterr().out


def test_it_runs_as_a_script(old):
    done = subprocess.run(
        [sys.executable, str(REPO / "crissp/testsuite/lib/repair.py")],
        capture_output=True,
        text=True,
        env={"CRISSP_ROOT": str(old), "PATH": "/usr/bin:/bin"},
        check=False,
    )
    assert done.returncode == 1 and "crissp repair:" in done.stdout


def test_without_git_there_is_no_commit(tmp_path, monkeypatch):
    def gone(*args, **kwargs):
        raise FileNotFoundError("git")

    monkeypatch.setattr(repair_git.subprocess, "run", gone)
    assert any(line.startswith("no commit yet") for line in repair.needs(tmp_path))


def test_anything_but_yes_is_the_usage(tmp_path, capsys):
    assert repair.main(["--force"], {"CRISSP_ROOT": str(tmp_path)}) == 2
    assert capsys.readouterr().out == "usage: crissp repair [--yes]\n"


def test_the_crissp_folder_keeps_its_own_walks_and_a_gitignore_is_made_when_there_is_none(tmp_path):
    root = tmp_path / "walked"
    bring_in(root)
    (root / "crissp/uxsuite/walks/first-visit.json").unlink()
    write(root / "crissp/uxsuite/walks/checkout.json", "{}")
    (root / ".gitignore").unlink()
    (root / "crissp/backlog/PLAN.md").unlink()
    (root / "crissp/CRISSP.md").write_text("an old framework\n")
    fixes = {r.key: r for r in repair.find(root)}
    assert list(fixes) == ["missing", "crissp-md", "gitignore"]
    assert "crissp/backlog/PLAN.md" in fixes["missing"].what and "first-visit" not in fixes["missing"].what
    assert " …) → added" in fixes["gitignore"].what
    for fix in fixes.values():
        fix.do()
    assert not (root / "crissp/uxsuite/walks/first-visit.json").exists() and keys(root) == []
    assert (root / ".gitignore").read_text().startswith("# --- C.R.I.S.S.P.: added by crissp repair\n")


def test_a_gitignore_without_a_last_newline_gets_one_before_the_rules(tmp_path):
    root = tmp_path / "nl"
    bring_in(root)
    rules = (repair.TEMPLATE / "gitignore.crissp").read_text().splitlines()
    (root / ".gitignore").write_text("\n".join(x for x in rules if x != ".DS_Store"))  # one rule short, no newline
    (fix,) = repair.find(root)
    assert fix.what == ".gitignore lacks 1 of the framework's rules (.DS_Store) → added"
    fix.do()
    assert (
        (root / ".gitignore")
        .read_text()
        .endswith("!*.tfvars.example\n# --- C.R.I.S.S.P.: added by crissp repair\n.DS_Store\n")
    )


def test_a_folder_never_brought_in_is_told_to_run_init(tmp_path):
    assert repair.needs(tmp_path)[0] == "not brought in: no crissp/ here; crissp init brings it in"


def test_plain_path_sources_in_changes_json_become_file_and_symbol(tmp_path, capsys):
    """F-20: the dashboard reads a source as {file, symbol}; a plain path becomes the file from the top."""
    root = tmp_path / "shop"
    bring_in(root)
    changes = {
        "changes": [
            {"id": "a", "sources": ["app/x.py", {"file": "app/y.py", "symbol": "def y"}]},
            {"id": "b", "sources": ["app/z/"]},
            "not an entry",
        ],
        "gaps": ["kept"],
    }
    write(root / "crissp/testsuite/changes.json", json.dumps(changes))
    assert "changes" in keys(root)
    repair.main([], {"CRISSP_ROOT": str(root)})
    assert "2 sources are plain paths" in capsys.readouterr().out
    repair.main(["--yes"], {"CRISSP_ROOT": str(root)})
    fixed = json.loads((root / "crissp/testsuite/changes.json").read_text())
    assert fixed["changes"][0]["sources"] == [
        {"file": "app/x.py", "symbol": ""},
        {"file": "app/y.py", "symbol": "def y"},
    ]
    assert fixed["changes"][1]["sources"] == [{"file": "app/z/", "symbol": ""}] and fixed["gaps"] == ["kept"]
    assert fixed["changes"][2] == "not an entry"  # what it does not understand, it leaves as it is
    assert "changes" not in keys(root)


def test_the_mcp_pin_follows_the_crissp_that_repairs(tmp_path, capsys):
    """F-20: .mcp.json pins crissp; a newer crissp's repair moves the pin to itself, never anything else in the file."""
    root = tmp_path / "shop"
    bring_in(root)
    mcp = {
        "mcpServers": {
            "crissp": {"command": "uvx", "args": ["crissp==0.1.2", "mcp"], "env": {"PYTHONUTF8": "1"}},
            "other": {"command": "x", "args": ["crissp==0.1.2"]},
        }
    }
    write(root / ".mcp.json", json.dumps(mcp))
    assert "mcp-pin" not in [r.key for r in repair.find(root)]  # no version known (not run as the crissp command)
    assert "mcp-pin" not in [r.key for r in repair.find(root, "0.1.2")]
    repair.main(
        ["--yes"], {"CRISSP_ROOT": str(root), "CRISSP_VERSION": "0.1.5", "VIBE_HOME": str(tmp_path / "vibe-home")}
    )  # F-24: keep the trust file out of a real ~/.vibe
    assert "crissp==0.1.2 → crissp==0.1.5" in capsys.readouterr().out
    fixed = json.loads((root / ".mcp.json").read_text())
    assert fixed["mcpServers"]["crissp"] == {
        "command": "uvx",
        "args": ["crissp==0.1.5", "mcp"],
        "env": {"PYTHONUTF8": "1"},
    }
    assert fixed["mcpServers"]["other"] == mcp["mcpServers"]["other"]
    write(root / ".mcp.json", json.dumps({"mcpServers": {"crissp": {"command": "uvx", "args": ["crissp", "mcp"]}}}))
    assert "mcp-pin" not in [r.key for r in repair.find(root, "0.1.5")]  # not pinned: left as it is


def test_the_agreement_gets_this_crissps_sessions_section(tmp_path, capsys):
    """F-21: crissp/CLAUDE.md's 'Sessions that stay small' is crissp's: added when missing, replaced when it differs."""
    root = tmp_path / "shop"
    bring_in(root)
    agreement = root / "crissp/CLAUDE.md"
    section = repair.section((repair.TEMPLATE / "crissp/CLAUDE.md").read_text(), repair.SESSIONS)
    assert section.startswith(repair.SESSIONS) and "/clear" in section and "## Working" not in section
    assert "sessions" not in keys(root)  # as init made it: in place

    write(agreement, "# shop\n\n## Own rules\n\nkept\n\n## Working with the product owner\n\n- ask\n")
    repair.main(["--yes"], {"CRISSP_ROOT": str(root)})
    assert "sessions" in capsys.readouterr().out
    stages = repair.section((repair.TEMPLATE / "crissp/CLAUDE.md").read_text(), repair.STAGES)  # F-130 lands too
    assert agreement.read_text() == (
        "# shop\n\n## Own rules\n\nkept\n\n" + stages + section + "## Working with the product owner\n\n- ask\n"
    )
    assert "sessions" not in keys(root)

    write(agreement, f"# shop\n\n{repair.SESSIONS}\n\nan old text\n\n## After\n\nkept\n")
    [r.do() for r in repair.find(root) if r.key == "sessions"]
    assert agreement.read_text() == f"# shop\n\n{section}## After\n\nkept\n"

    write(agreement, f"# shop\n\n{repair.SESSIONS}\n\nold, at the end")
    [r.do() for r in repair.find(root) if r.key == "sessions"]
    assert agreement.read_text() == f"# shop\n\n{section}"

    write(agreement, "# shop\n\nno sections, no newline")
    [r.do() for r in repair.find(root) if r.key == "sessions"]
    assert agreement.read_text() == f"# shop\n\nno sections, no newline\n\n{section}"

    agreement.unlink()
    assert "sessions" not in keys(root)  # no agreement: `missing` makes it from the template


def test_the_agreement_gets_this_crissps_six_stages(tmp_path, capsys):
    """F-130: crissp/CLAUDE.md's 'The six stages' is crissp's (a session says the stage on a <!-- CRISSP --> prompt):
    added before 'Sessions that stay small' when missing, else before 'Working with the product owner', else at the
    end; replaced when it differs."""
    root = tmp_path / "shop"
    bring_in(root)
    agreement = root / "crissp/CLAUDE.md"
    section = repair.section((repair.TEMPLATE / "crissp/CLAUDE.md").read_text(), repair.STAGES)
    assert section.startswith(repair.STAGES) and "<!-- CRISSP" in section and "call `stage`" in section
    assert "stages" not in keys(root)  # as init made it: in place
    sessions = repair.section(agreement.read_text(), repair.SESSIONS)

    write(agreement, f"# shop\n\n{sessions}## Working with the product owner\n\n- ask\n")
    repair.main(["--yes"], {"CRISSP_ROOT": str(root)})
    assert "The six stages" in capsys.readouterr().out
    assert agreement.read_text() == f"# shop\n\n{section}{sessions}## Working with the product owner\n\n- ask\n"

    write(agreement, f"# shop\n\n{repair.STAGES}\n\nan old text\n\n{sessions}")
    [r.do() for r in repair.find(root) if r.key == "stages"]
    assert agreement.read_text() == f"# shop\n\n{section}{sessions}"

    write(agreement, "# shop\n\n## Working with the product owner\n\n- ask\n")
    [r.do() for r in repair.find(root) if r.key == "stages"]
    assert agreement.read_text() == f"# shop\n\n{section}## Working with the product owner\n\n- ask\n"

    write(agreement, "# shop\n\nno sections")
    [r.do() for r in repair.find(root) if r.key == "stages"]
    assert agreement.read_text() == f"# shop\n\nno sections\n\n{section}"


def test_vibe_config_and_trust_are_put_in_place(tmp_path):
    """F-24 / E5-F1-01: a project brought in before Vibe onboarding gets .vibe/config.toml and a trust entry."""
    root = tmp_path / "shop"
    bring_in(root)
    home = tmp_path / "vibe"
    home.mkdir()
    write(home / "trusted_folders.toml", 'trusted = [\n    "/elsewhere",\n]\nuntrusted = []\n')
    fix = next(r for r in repair.find(root, "9.9.9", home) if r.key == "vibe")
    assert "crissp==9.9.9" in fix.what and "trusted" in fix.what
    fix.do()
    assert "crissp==9.9.9" in (root / ".vibe" / "config.toml").read_text()
    db = (home / "trusted_folders.toml").read_text()
    assert f'"{root}"' in db and '"/elsewhere"' in db
    assert "vibe" not in [r.key for r in repair.find(root, "9.9.9", home)]  # in place now


def test_vibe_repair_needs_a_version_and_a_brought_in_project(tmp_path):
    root = tmp_path / "x"
    assert "vibe" not in [r.key for r in repair.find(root, "9.9.9", tmp_path)]  # not brought in
    bring_in(root)
    assert "vibe" not in [r.key for r in repair.find(root)]  # no version known: not run as the crissp command
    home = tmp_path / "no-vibe-home"  # no Vibe installed: the config is still made, no trust file appears
    fix = next(r for r in repair.find(root, "9.9.9", home) if r.key == "vibe")
    fix.do()
    assert (root / ".vibe" / "config.toml").is_file() and not home.exists()
    write(root / ".vibe/config.toml", "# ours\n")
    assert "vibe" not in [r.key for r in repair.find(root, "9.9.9", home)]  # config there, no Vibe home: nothing to do
    home2 = tmp_path / "vibe2"
    home2.mkdir()
    write(home2 / "trusted_folders.toml", f'trusted = [\n    "{root}",\n]\n')
    assert "vibe" not in [r.key for r in repair.find(root, "9.9.9", home2)]  # config there and trusted: nothing to do


def test_vibe_repair_leaves_an_untrusted_folder_and_an_unknown_file_alone(tmp_path):
    """F-26: a folder the user marked untrusted is never proposed for trust, nor is one in a file crissp does not
    know; with the config in place there is then nothing to do."""
    root = tmp_path / "shop"
    bring_in(root)
    home = tmp_path / "vibe"
    home.mkdir()
    for text in (f'trusted = []\nuntrusted = [\n    "{root}",\n]\n', "trusted = [\n"):
        write(home / "trusted_folders.toml", text)
        (root / ".vibe/config.toml").unlink(missing_ok=True)
        fix = next(r for r in repair.find(root, "9.9.9", home) if r.key == "vibe")
        assert "trusted" not in fix.what
        fix.do()
        assert (home / "trusted_folders.toml").read_text() == text
        assert "vibe" not in [r.key for r in repair.find(root, "9.9.9", home)]


def test_vibe_trust_alone_when_the_config_is_already_there(tmp_path):
    """F-24: .vibe/config.toml exists but the folder is not trusted: only the trust entry is added, config kept."""
    root = tmp_path / "shop"
    bring_in(root)
    write(root / ".vibe/config.toml", "# ours\n")
    home = tmp_path / "vibe"
    home.mkdir()
    write(home / "trusted_folders.toml", "trusted = []\n")
    fix = next(r for r in repair.find(root, "9.9.9", home) if r.key == "vibe")
    assert "config.toml" not in fix.what and "trusted" in fix.what
    fix.do()
    assert (root / ".vibe/config.toml").read_text() == "# ours\n"  # never overwritten
    assert f'"{root}"' in (home / "trusted_folders.toml").read_text()


def test_the_vibe_pin_follows_the_crissp_that_repairs(tmp_path, capsys):
    """F-27: .vibe/config.toml pins crissp like .mcp.json; repair moves both, keeping the file's comments and other
    servers; an unpinned, unknown or ambiguous config is left as it is."""
    root = tmp_path / "shop"
    bring_in(root)
    config = root / ".vibe/config.toml"
    text = (
        '# ours\n[[mcp_servers]]\nname = "crissp"\ntransport = "stdio"\ncommand = "uvx"\n'
        'args = ["crissp==0.1.2", "mcp"]\n\n[[mcp_servers]]\nname = "other"\nargs = ["x"]\n'
    )
    write(config, text)
    assert "vibe-pin" not in [r.key for r in repair.find(root)]  # no version known
    assert "vibe-pin" not in [r.key for r in repair.find(root, "0.1.2")]  # already this crissp
    repair.main(["--yes"], {"CRISSP_ROOT": str(root), "CRISSP_VERSION": "0.1.5", "VIBE_HOME": str(tmp_path / "none")})
    assert ".vibe/config.toml: crissp==0.1.2 → crissp==0.1.5" in capsys.readouterr().out
    assert config.read_text() == text.replace("crissp==0.1.2", "crissp==0.1.5")
    for other in (
        '[[mcp_servers]]\nname = "crissp"\nargs = ["crissp", "mcp"]\n',  # not pinned
        "not toml [\n",  # not TOML
        'mcp_servers = "x"\n',  # not a list of servers
        '# "crissp==0.1.2"\n[[mcp_servers]]\nname = "crissp"\nargs = ["crissp==0.1.2"]\n',
    ):  # twice in the text
        write(config, other)
        assert "vibe-pin" not in [r.key for r in repair.find(root, "0.1.5")]
    config.unlink()
    assert "vibe-pin" not in [r.key for r in repair.find(root, "0.1.5")]  # no config: `vibe` makes it


def test_the_lint_hook_is_made_and_turned_on(tmp_path, capsys):
    """F-50: a project brought in before the hook gets .githooks/pre-commit and core.hooksPath on --yes."""
    root = tmp_path / "shop"
    bring_in(root)
    (root / ".githooks/pre-commit").unlink()
    git(root, "init", "-q")
    assert repair.main([], {"CRISSP_ROOT": str(root)}) == 1
    out = capsys.readouterr().out
    assert "  git-hook " in out and ".githooks/pre-commit is not there" in out and "core.hooksPath" in out
    assert not (root / ".githooks/pre-commit").exists()  # said, not done
    assert repair.main(["--yes"], {"CRISSP_ROOT": str(root)}) == 0
    hook = root / ".githooks/pre-commit"
    assert hook.read_text() == (repair.TEMPLATE / "githooks/pre-commit").read_text() and hook.stat().st_mode & 0o111
    assert repair.hook.state(root) == "on" and "git-hook" not in keys(root)


def test_an_older_hook_is_crissps_own_again(tmp_path, capsys):
    """F-205: .githooks/pre-commit is crissp's (the commit check refuses another); an older crissp's hook was kept,
    so the commit check refused it and repair never put it right: the project copied it in by hand."""
    root = tmp_path / "shop"
    bring_in(root)
    hook_file = root / ".githooks/pre-commit"
    hook_file.write_text("#!/bin/sh\nexec uvx crissp==0.2.5 hook\n")
    hook_file.chmod(0o644)
    git(root, "init", "-q")
    repair.hook.turn_on(root)
    assert any(".githooks/pre-commit" in f for f in repair.guards.drift(root, repair.ENGINE))  # refused as it is
    (fix,) = [r for r in repair.find(root) if r.key == "git-hook"]
    assert "differs from crissp's" in fix.what and "core.hooksPath" not in fix.what
    assert "engine" not in keys(root)  # the git-hook repair, said once
    fix.do()
    assert (
        hook_file.read_text() == (repair.TEMPLATE / "githooks/pre-commit").read_text()
        and hook_file.stat().st_mode & 0o111
    )
    assert "git-hook" not in keys(root) and not any("pre-commit" in f for f in repair.guards.drift(root, repair.ENGINE))


def test_hooks_of_its_own_are_never_switched_off_they_are_said(tmp_path):
    root = tmp_path / "shop"
    bring_in(root)
    git(root, "init", "-q")
    write(root / ".git/hooks/pre-commit", "#!/bin/sh\n")
    assert "git-hook" not in keys(root)
    assert any("switch them off" in line for line in repair.needs(root))
    (root / ".git/hooks/pre-commit").unlink()
    git(root, "config", "core.hooksPath", ".husky")
    assert "git-hook" not in keys(root)
    assert any("core.hooksPath is .husky" in line for line in repair.needs(root))


def test_without_git_the_hook_file_is_made_and_nothing_is_turned_on(tmp_path):
    root = tmp_path / "shop"
    bring_in(root)
    (root / ".githooks/pre-commit").unlink()
    (fix,) = [r for r in repair.find(root) if r.key == "git-hook"]
    assert "core.hooksPath" not in fix.what
    fix.do()
    assert (root / ".githooks/pre-commit").is_file() and repair.hook.state(root) == "no-git"


def test_the_frameworks_own_checkout_gets_the_hook_turned_on_only(tmp_path, monkeypatch):
    """crissp's own repository commits its .githooks/pre-commit; repair only sets core.hooksPath there."""
    monkeypatch.setattr(repair_kit, "ENGINE", tmp_path / "eng" / "crissp")
    write(tmp_path / "eng/crissp/uxsuite/ux_team.py", "")
    git(tmp_path / "eng", "init", "-q")
    (fix,) = repair.find(tmp_path / "eng")
    assert fix.key == "git-hook" and "not there" not in fix.what
    fix.do()
    assert repair.hook.state(tmp_path / "eng") == "on" and not (tmp_path / "eng/.githooks").exists()


OLD_VIBE = '[[mcp_servers]]\nname = "crissp"\ntransport = "stdio"\ncommand = "uvx"\nargs = ["crissp==9.9.9", "mcp"]\n'


def test_a_vibe_config_that_does_not_name_the_folder_is_written_anew(tmp_path):
    """F-100: the config crissp wrote before names no folder, so Vibe's desktop app gets no tools: repair writes it
    anew, with cwd and CRISSP_ROOT for this folder and the pin it had."""
    root = tmp_path / "p"
    bring_in(root)
    write(root / ".vibe/config.toml", OLD_VIBE)
    fix = next(r for r in repair.find(root, "9.9.9") if r.key == "vibe")
    assert "does not name this folder" in fix.what
    fix.do()
    server = tomllib.loads((root / ".vibe/config.toml").read_text())["mcp_servers"][0]
    assert server["cwd"] == str(root) and server["env"] == {
        "CRISSP_ROOT": str(root),
        "PATH": repair.vibe.steady(repair.os.environ["PATH"]),
    }
    assert server["args"] == ["crissp==9.9.9", "mcp"]
    assert "vibe" not in [r.key for r in repair.find(root, "9.9.9")]


def test_a_vibe_config_with_servers_of_its_own_is_said_not_written(tmp_path):
    """F-100: other servers, or anything crissp did not write, stay: what to add by hand is said instead."""
    root = tmp_path / "p"
    bring_in(root)
    write(
        root / ".vibe/config.toml", OLD_VIBE + '\n[[mcp_servers]]\nname = "other"\ntransport = "stdio"\ncommand = "x"\n'
    )
    assert "vibe" not in [r.key for r in repair.find(root, "9.9.9")]
    assert any("servers of its own" in n and str(root) in n for n in repair.needs(root))
    for text in ("not = [toml", 'model = "x"\n' + OLD_VIBE):  # unreadable, or settings of its own: left alone
        write(root / ".vibe/config.toml", text)
        assert "vibe" not in [r.key for r in repair.find(root, "9.9.9")]
    write(root / ".vibe/config.toml", repair.vibe.config(root, "uvx", ["crissp==9.9.9", "mcp"]))
    assert not any("vibe" in n for n in repair.needs(root))


def test_a_vibe_config_in_git_is_said(tmp_path):
    """F-100: the config names one machine's folder now: one that is still in git is to be removed from it."""
    root = tmp_path / "p"
    bring_in(root)
    git(root, "init", "-q")
    write(root / ".vibe/config.toml", repair.vibe.config(root, "uvx", ["crissp==9.9.9", "mcp"]))
    git(root, "add", "-f", ".vibe/config.toml")
    assert any("git rm --cached .vibe/config.toml" in n for n in repair.needs(root))


def test_the_frameworks_own_checkout_gets_a_vibe_config_for_its_own_server(tmp_path, monkeypatch):
    """F-100: in the framework's checkout Vibe starts the checkout's server, with the Python that repairs."""
    monkeypatch.setattr(repair_kit, "ENGINE", tmp_path / "eng" / "crissp")
    write(tmp_path / "eng/crissp/tool/server.py", "")
    fix = next(r for r in repair.find(tmp_path / "eng") if r.key == "vibe")
    fix.do()
    server = tomllib.loads((tmp_path / "eng/.vibe/config.toml").read_text())["mcp_servers"][0]
    assert server["command"] == sys.executable
    assert server["args"] == ["-I", str(tmp_path / "eng/crissp/tool/server.py")]
    assert not any("vibe" in n for n in repair.needs(tmp_path / "eng"))


def test_without_git_a_vibe_config_is_not_said_to_be_in_git(tmp_path, monkeypatch):
    root = tmp_path / "p"
    bring_in(root)
    write(root / ".vibe/config.toml", repair.vibe.config(root, "uvx", ["crissp==9.9.9", "mcp"]))

    def no_git(*args, **kwargs):
        raise OSError("no git")

    monkeypatch.setattr(repair_git.subprocess, "run", no_git)
    assert repair.vibe_needs(root) == []


OLD_AGENTS = (
    "# shop — for agents\n\nRead `crissp/AGENTS.md` (what an agent next to the main session must know) and "
    "`crissp/CLAUDE.md` (the agreement).\n"
)
OLD_INTRO = (
    "The agreement is **crissp/CLAUDE.md**: read it first, it applies to every agent. This file only adds what is "
    "specific to\nworking as an agent next to the main session.\n"
)


def test_the_agent_files_of_an_older_crissp_get_the_first_moves_and_the_skill(tmp_path):
    """F-110/F-111: a project brought in earlier has the old pointer AGENTS.md, the old crissp/AGENTS.md intro and no
    crissp skill: repair brings all three, each only where it is crissp's own text."""
    root = tmp_path / "shop"
    bring_in(root)
    write(root / "AGENTS.md", OLD_AGENTS)
    sub = root / "crissp/AGENTS.md"
    write(sub, sub.read_text().split("\n\n", 1)[0] + "\n\n" + OLD_INTRO + "\n" + sub.read_text().split("\n\n", 2)[2])
    (root / repair.SKILL).unlink()
    fix = next(r for r in repair.find(root) if r.key == "agents")
    assert "AGENTS.md" in fix.what and "crissp/AGENTS.md" in fix.what and repair.SKILL in fix.what
    fix.do()
    text = (root / "AGENTS.md").read_text()
    assert text.startswith("# shop — for agents\n") and "`brief`" in text and "{{" not in text
    assert "ignores this file" in sub.read_text() and OLD_INTRO not in sub.read_text()
    assert (root / repair.SKILL).read_text() == (repair.TEMPLATE / "agents/skills/crissp/SKILL.md").read_text()
    assert "agents" not in keys(root)


def test_agent_files_a_project_wrote_itself_are_left_and_an_old_skill_is_brought_current(tmp_path):
    root = tmp_path / "own"
    bring_in(root)
    write(root / "AGENTS.md", "# own rules\n")
    write(root / repair.SKILL, "an older skill\n")
    fix = next(r for r in repair.find(root) if r.key == "agents")
    assert fix.what.startswith(repair.SKILL)
    fix.do()
    assert (root / "AGENTS.md").read_text() == "# own rules\n" and "agents" not in keys(root)


def older_suites(root: Path, **own) -> None:
    """suites.json as crissp init wrote it before the quality, licenses and dast steps (F-145), with the project's own."""
    data = json.loads((repair.TEMPLATE / repair.SUITES).read_text().replace("{{PRODUCT}}", "x"))
    data["steps"] = [s for s in data["steps"] if s["key"] not in {"quality", "licenses", "dast"}]
    data["steps"].append({"key": "e2e", "label": "E2E", "run": "npm run e2e", "dir": "app/frontend"})
    data["paths"] = [{**r, "steps": [k for k in r["steps"] if k != "quality"]} for r in data["paths"]]
    data["paths"].append({"match": "docs/", "steps": ["e2e"]})
    for key in ("quality", "dast", "licenses"):
        data["audit"].pop(key)
    data["audit"].update(own)
    write(root / repair.SUITES, json.dumps(data))


def test_a_project_brought_in_earlier_gets_the_new_steps_and_keeps_its_own(tmp_path, capsys):
    """F-145: quality, licenses and dast (and their audit settings) are added; the project's own steps, rules and
    settings stay as they are."""
    root = tmp_path / "earlier"
    bring_in(root)
    older_suites(root, licenses={"allow": {"chart": "bought (contract 12)"}})
    fix = next(r for r in repair.find(root) if r.key == "new-steps")
    assert fix.what == (
        "crissp/testsuite/suites.json: without the steps quality, licenses, dast → added from the template, "
        "with audit.quality and audit.dast (quality where sast runs)"
    )
    fix.do()
    data = json.loads((root / repair.SUITES).read_text())
    template = json.loads((repair.TEMPLATE / repair.SUITES).read_text())
    assert [s["key"] for s in data["steps"]] == [
        "backend",
        "backend-lint",
        "frontend",
        "frontend-lint",
        "audit",
        "secrets",
        "sast",
        "e2e",
        "quality",
        "licenses",
        "dast",
    ]
    assert data["steps"][-1] == template["steps"][-1]
    assert data["paths"] == [*template["paths"], {"match": "docs/", "steps": ["e2e"]}]
    assert data["audit"]["dast"] == template["audit"]["dast"]
    assert data["audit"]["quality"] == template["audit"]["quality"]
    assert data["audit"]["licenses"] == {"allow": {"chart": "bought (contract 12)"}}
    assert "new-steps" not in keys(root)


def test_new_steps_are_only_said_where_the_steps_are_the_projects_own(tmp_path, monkeypatch):
    root = tmp_path / "partly"
    write(root / repair.SUITES, json.dumps({"steps": [{"key": "api", "run": "x"}], "audit": None}))
    fix = next(r for r in repair.find(root) if r.key == "new-steps")
    assert "audit.quality, audit.licenses and audit.dast" in fix.what and "where sast runs" not in fix.what
    fix.do()
    data = json.loads((root / repair.SUITES).read_text())
    assert (
        [s["key"] for s in data["steps"]] == ["api", "quality", "licenses", "dast"]
        and set(data["audit"]) == {"quality", "dast", "licenses"}
        and "paths" not in data
    )
    write(root / repair.SUITES, json.dumps({"steps": [{"key": "api"}], "audit": ["odd"]}))
    assert next(r for r in repair.find(root) if r.key == "new-steps").what.endswith("added from the template")
    write(root / repair.SUITES, json.dumps({"steps": []}))
    assert "new-steps" not in keys(root)  # no steps: `steps` brings the template's, new ones among them
    write(root / repair.SUITES, json.dumps({"steps": OLD_STEPS}))
    assert "new-steps" not in keys(root) and "steps" in keys(root)
    monkeypatch.setattr(repair, "is_engine", lambda _: True)
    write(root / repair.SUITES, json.dumps({"steps": [{"key": "api"}]}))
    assert "new-steps" not in keys(root)  # the framework's own steps are its own


def test_an_older_crissp_never_moves_the_pin_back_and_says_so(tmp_path, capsys):
    """F-170: a bare `uvx crissp` (what uv cached) or an old `crissp` on PATH used to move every pin down to itself;
    now the pin moves up only, and the older crissp says it is older."""
    root = tmp_path / "shop"
    bring_in(root)
    write(
        root / ".mcp.json", json.dumps({"mcpServers": {"crissp": {"command": "uvx", "args": ["crissp==0.2.2", "mcp"]}}})
    )
    write(root / "deploy.sh", "exec uvx crissp==0.2.2 deploy\n")
    vibe_home = str(tmp_path / "vibe-home")
    env = {"CRISSP_ROOT": str(root), "CRISSP_VERSION": "0.1.9", "VIBE_HOME": vibe_home}
    assert "mcp-pin" not in [r.key for r in repair.find(root, "0.1.9")]
    repair.main(["--yes"], env)
    out = capsys.readouterr().out
    assert (
        "this crissp (0.1.9) is older than the project's pin crissp==0.2.2 (.mcp.json): nothing was moved back" in out
    )
    assert "uvx crissp@latest repair --yes" in out and repair.RESTART not in out
    assert "crissp==0.2.2" in (root / ".mcp.json").read_text() and "crissp==0.2.2" in (root / "deploy.sh").read_text()
    assert '"crissp==0.2.2"' in (root / ".vibe/config.toml").read_text()  # made anew: the pin, never the older one
    assert repair.older(root, "0.2.2") == [] and repair.older(root, None) == []
    assert repair.older(tmp_path / "none", "0.1.9") == []


def test_a_pin_that_moves_says_to_restart_the_open_sessions(tmp_path, capsys):
    """F-170: a session started before the upgrade keeps the older crissp's tools in memory."""
    root = tmp_path / "shop"
    bring_in(root)
    write(
        root / ".mcp.json", json.dumps({"mcpServers": {"crissp": {"command": "uvx", "args": ["crissp==0.2.2", "mcp"]}}})
    )
    repair.main(["--yes"], {"CRISSP_ROOT": str(root), "CRISSP_VERSION": "0.2.3", "VIBE_HOME": str(tmp_path / "v")})
    out = capsys.readouterr().out
    assert "crissp==0.2.2 → crissp==0.2.3" in out and repair.RESTART in out and "/mcp" in repair.RESTART
    repair.main(["--yes"], {"CRISSP_ROOT": str(root), "CRISSP_VERSION": "0.2.3", "VIBE_HOME": str(tmp_path / "v")})
    assert repair.RESTART not in capsys.readouterr().out  # nothing moved: nothing to restart


def test_a_pin_moves_up_only(tmp_path):
    assert repair_agents.up("crissp==0.2.2", "0.2.3") and repair_agents.up("crissp==oops", "0.2.3")
    assert not repair_agents.up("crissp==0.2.3", "0.2.3") and not repair_agents.up("crissp==0.2.4", "0.2.3")
    assert not repair_agents.up("crissp==0.2.2", "0+unknown")
    assert repair_agents.newest("0.2.3", "0.2.2") == "0.2.3" and repair_agents.newest("0.1.9", "0.2.2") == "0.2.2"
    assert repair_agents.newest(None, "0.2.2") == "0.2.2" and repair_agents.newest("0.2.3", None) == "0.2.3"


def test_a_crissp_file_changed_by_hand_is_crissps_own_again(tmp_path, monkeypatch):
    """F-171: a file crissp owns that an agent edits gets crissp's copy back (the chart's templates excepted: F-199)."""
    bring_in(tmp_path)
    monkeypatch.setattr(repair.guards, "OWNED", (*repair.guards.OWNED, ("crissp/own.md", "CRISSP.md")))
    assert repair.fix_engine(tmp_path) is None  # not there: crissp repair's missing, never this one
    write(tmp_path / "crissp/own.md", "loosened\n")
    fix = repair.fix_engine(tmp_path)
    assert fix.key == "engine" and "crissp/own.md (changed)" in fix.what
    fix.do()
    assert (tmp_path / "crissp/own.md").read_bytes() == (repair.ENGINE / "CRISSP.md").read_bytes()
    assert repair.fix_engine(tmp_path) is None


def deploy_json(root: Path, chart: str | None) -> None:
    data = json.loads((repair.ENGINE / "deploy/deploy.json").read_text())
    if chart is None:
        del data["cluster"]["chart"]
    else:
        data["cluster"]["chart"] = chart
    write(root / repair.DEPLOY, json.dumps(data))


def test_repair_never_overwrites_or_moves_a_products_chart(tmp_path):
    """F-199: crissp repair --yes put the generic chart back over a product's own templates and moved the product's
    files into crissp/not-crissp/. A chart that differs from crissp's is the product's: repair leaves it and says so
    under "Needs you" (a chart of the product's own goes in its own folder, with deploy.json cluster.chart)."""
    bring_in(tmp_path)
    git(tmp_path, "init", "-q")
    chart = repair.ENGINE / "deploy/helm/app/templates"
    first = sorted(chart.iterdir())[0]
    write(tmp_path / "crissp/deploy/helm/app/templates" / first.name, "kind: Mine\n")
    write(tmp_path / "crissp/deploy/helm/app/templates/mine.yaml", "kind: Secret\n")
    for chart_is in (None, "./crissp/deploy/helm/app/"):  # crissp's chart is the one deployed
        deploy_json(tmp_path, chart_is)
        assert repair.fix_engine(tmp_path) is None
        said = [n for n in repair.needs(tmp_path) if "helm/app" in n]
        assert len(said) == 1 and f"{first.name} (changed)" in said[0] and "mine.yaml (added)" in said[0]
        assert "cluster.chart" in said[0] and "repair leaves" in said[0]
    repair.main(["--yes"], {"CRISSP_ROOT": str(tmp_path)}, lint=lambda *a: None)
    assert (tmp_path / "crissp/deploy/helm/app/templates" / first.name).read_text() == "kind: Mine\n"
    assert (tmp_path / "crissp/deploy/helm/app/templates/mine.yaml").read_text() == "kind: Secret\n"
    assert not (tmp_path / "crissp/not-crissp").exists()
    deploy_json(tmp_path, "deploy/helm/mine")  # the product's own chart elsewhere: crissp's is not deployed
    assert repair.fix_engine(tmp_path) is None
    assert not [n for n in repair.needs(tmp_path) if "helm/app" in n]
    (tmp_path / repair.DEPLOY).write_text("not json")
    assert repair.chart_needs(tmp_path)  # no settings: crissp's chart is the one
    for f in (tmp_path / "crissp/deploy/helm/app/templates").iterdir():
        f.unlink()
    assert repair.chart_needs(tmp_path) == []  # crissp's own unchanged (none here): nothing to say


def test_a_project_without_an_image_policy_gets_the_templates(tmp_path):
    """F-172."""
    bring_in(tmp_path)
    assert repair.fix_image_policy(tmp_path) is None  # the template has one
    data = json.loads((tmp_path / repair.SUITES).read_text())
    del data["audit"]["image_policy"]
    write(tmp_path / repair.SUITES, json.dumps(data))
    fix = repair.fix_image_policy(tmp_path)
    assert fix.key == "images" and "dhi.io, docker.io/library" in fix.what
    fix.do()
    assert json.loads((tmp_path / repair.SUITES).read_text())["audit"]["image_policy"] == {
        "registries": ["dhi.io", "docker.io/library"],
        "digest": True,
    }


def test_the_guard_is_written_for_vibe_and_claude_and_kept_when_only_one_is_off(tmp_path):
    """F-175: both agents' files; when one is in place, only the other is written."""
    bring_in(tmp_path)
    assert repair.fix_guard(tmp_path, None) is None  # no version, no guard command
    repair.fix_guard(tmp_path, "0.2.3").do()
    hooks, settings = tmp_path / ".vibe/hooks.toml", tmp_path / ".claude/settings.json"
    assert "guard" in hooks.read_text() and "PreToolUse" in settings.read_text()
    assert "crissp==0.2.3 practices --claude post_tool" in settings.read_text()  # E11-F4-03: the practices too
    assert "crissp==0.2.3 practices --vibe post_agent" in hooks.read_text()  # E11-F4-04: Vibe's too
    assert repair.fix_guard(tmp_path, "0.2.3") is None
    hooks.write_text("# mine\n")
    fix = repair.fix_guard(tmp_path, "0.2.3")
    assert fix.what.startswith(".vibe/hooks.toml") and ".claude" not in fix.what
    before = settings.read_text()
    fix.do()
    assert "guard" in hooks.read_text() and settings.read_text() == before
    settings.write_text("{}")
    fix = repair.fix_guard(tmp_path, "0.2.3")
    assert fix.what.startswith(".claude/settings.json")
    fix.do()
    assert "PreToolUse" in settings.read_text()
    settings.write_text("not json")
    assert repair.fix_guard(tmp_path, "0.2.3") is None  # a broken settings file is not ours to rewrite


def test_the_guard_fix_writes_on_what_the_pins_fix_moved_before_it(tmp_path):
    """F-201: repair plans every fix, then does them in order: the guard's settings.json must be read when it is
    written, or the pins fix's move of an older pin elsewhere in the file is written back."""
    bring_in(tmp_path)
    settings = tmp_path / ".claude/settings.json"
    write(settings, json.dumps({"statusLine": {"command": "uvx crissp==0.2.4 status"}}))
    guard = repair.fix_guard(tmp_path, "0.2.6")
    write(settings, json.dumps({"statusLine": {"command": "uvx crissp==0.2.6 status"}}))  # the pins fix, done first
    guard.do()
    text = settings.read_text()
    assert "crissp==0.2.4" not in text and "PreToolUse" in text


def test_a_project_that_names_no_python_hears_which_to_set(tmp_path):
    """F-173."""
    bring_in(tmp_path)
    assert repair.python_needs(tmp_path) == []
    data = json.loads((tmp_path / repair.SUITES).read_text())
    del data["python"]
    write(tmp_path / repair.SUITES, json.dumps(data))
    (said,) = repair.python_needs(tmp_path)
    assert "names no Python" in said and repair.python_of(tmp_path) in said
    assert repair.python_of(tmp_path) == "3.15" and '"python": "3.15"' in said  # the newest, not the one running


def test_a_removed_chapter_of_the_standard_comes_back_and_an_older_one_is_this_crissps(tmp_path):
    """E12-F1-05 (D-08): the standard lands in every project; repair puts a removed chapter back and brings the newer
    standard over an older one, like CRISSP.md."""
    root = tmp_path / "standard"
    bring_in(root)
    chapter, template = root / "crissp/standards/07-multi-tenancy.md", root / "crissp/standards/templates/adr.md"
    chapter.unlink()
    template.unlink()
    (root / "crissp/standards/00-principles.md").write_text("an older standard\n")
    fixes = {r.key: r for r in repair.find(root)}
    assert list(fixes) == ["standards", "engine"]
    said = fixes["standards"].what
    assert "crissp/standards/07-multi-tenancy.md" in said and "templates/adr.md" in said
    for fix in fixes.values():
        fix.do()
    for rel in ("07-multi-tenancy.md", "templates/adr.md", "00-principles.md"):
        assert (root / "crissp/standards" / rel).read_bytes() == (repair.ENGINE / "standards" / rel).read_bytes()
    assert keys(root) == []


def test_a_folder_not_brought_in_gets_no_standard(tmp_path):
    assert repair_standards.fix_standards(tmp_path) is None
