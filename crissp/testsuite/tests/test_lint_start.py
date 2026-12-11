"""F-155: switching the frontend lint on takes no effort. crissp repair --yes and crissp init write the lint baseline of
every frontend_lint step that has none (lib/lint_start.py), and `crissp lint --baseline` writes them all again, with no
paths to type. npm and the tools are stand-ins (test_frontend_lint.Npm): no test reaches the network."""

import json
import sys
from pathlib import Path

import pytest
from test_frontend_lint import Npm

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import baseline_limits
import lint_ratchet
import lint_start
import repair
import repair_baselines
import ruff_hold

NOW = baseline_limits.held(Path("/nowhere"))  # crissp's limits: what a baseline written now records

STEPS = [
    {
        "key": "frontend-lint",
        "label": "Frontend lint",
        "dir": "app/frontend",
        "run": "frontend_lint",
        "when": "app/frontend/package.json",
    },
    {"key": "admin-lint", "label": "Admin lint", "dir": "app", "run": "frontend_lint --react-compiler admin"},
    {"key": "backend-lint", "label": "Backend lint", "dir": "app/backend", "run": "ruff_check ."},
    {"key": "web-lint", "label": "Web lint", "dir": "app/web", "run": "frontend_lint", "when": "app/web/package.json"},
]


@pytest.fixture
def shop(tmp_path):
    root = tmp_path / "shop"
    (root / "crissp/testsuite").mkdir(parents=True)
    (root / "crissp/testsuite/suites.json").write_text(json.dumps({"product": "Shop", "steps": STEPS}))
    for part in ("app/frontend", "app/admin"):
        (root / part / "src").mkdir(parents=True)
        (root / part / "package.json").write_text("{}")
        (root / part / "src/old.js").write_text("x\n")
    return root


def env(root: Path) -> dict:
    return {"CRISSP_CACHE": str(root.parent / "cache"), "CRISSP_STAGED": "/never/used"}


def test_every_frontend_lint_step_that_is_there_gets_its_baseline_once(shop, capsys):
    assert lint_start.pending(shop) == ["app/frontend", "app/admin"]  # web-lint: no app/web yet
    npm = Npm(found={"src/old.js": ["no-undef"]})
    assert lint_start.start(shop, env(shop), run=npm, which=lambda n: n) == 0
    folders = json.loads((shop / lint_ratchet.BASELINE).read_text())["folders"]
    assert {k: v["files"]["src/old.js"]["rules"] for k, v in folders.items()} == {
        "app/frontend": {"no-undef": 1},
        "app/admin": {"no-undef": 1},
    }
    admin = [
        env_
        for (tool, _, cwd), env_ in zip(npm.calls, npm.envs, strict=False)
        if tool == "eslint" and cwd.name == "admin"
    ]
    assert admin[0]["CRISSP_REACT_COMPILER"] == "1" and "CRISSP_STAGED" not in admin[0]  # as its step runs it
    assert "Frontend lint: the lint baseline of app/frontend" in capsys.readouterr().out
    assert lint_start.pending(shop) == []
    npm = Npm()
    assert lint_start.start(shop, env(shop), run=npm, which=lambda n: n) == 0
    assert npm.calls == []  # there already: nothing to do


def test_redo_writes_every_baseline_again_from_what_is_found_now(shop):
    assert lint_start.start(shop, env(shop), run=Npm(found={"src/old.js": ["no-undef"]}), which=lambda n: n) == 0
    assert lint_start.start(shop, env(shop), redo=True, run=Npm(), which=lambda n: n) == 0
    folders = json.loads((shop / lint_ratchet.BASELINE).read_text())["folders"]
    written = {"files": {}, "rules": sorted(lint_ratchet.TAKEN_IN), "limits": {"files": NOW}}  # E11-F1-06, E12-F1-06
    assert folders == {"app/frontend": written, "app/admin": written}


def test_a_lint_that_cannot_run_writes_no_baseline_and_says_how_to_later(shop, capsys):
    assert lint_start.start(shop, env(shop), run=Npm(), which=lambda n: None) == 1
    assert "crissp lint --baseline writes it once the lint can run" in capsys.readouterr().out
    assert lint_start.pending(shop) == ["app/frontend", "app/admin"]


def test_the_command_line(shop, capsys, monkeypatch):
    calls = []
    monkeypatch.setattr(lint_start, "start", lambda root, env, redo=False: calls.append((root, redo)) or 0)
    assert lint_start.main(["--redo"], {"CRISSP_ROOT": str(shop)}) == 0
    assert calls == [(shop, True)]
    assert lint_start.main(["--what"], {}) == 2
    assert lint_start.main([], {"CRISSP_ROOT": str(shop.parent)}) == 0  # no project, no steps
    assert "no frontend_lint or ruff_check step here" in capsys.readouterr().out


def test_repair_says_a_missing_baseline_and_yes_writes_it(shop, capsys, monkeypatch):
    monkeypatch.setattr(repair, "brought_in", lambda root: True)
    monkeypatch.setattr(repair_baselines, "brought_in", lambda root: True)
    assert repair_baselines.fix_lint_baseline(shop).what.startswith("no lint baseline for app/frontend, app/admin →")
    repair_baselines.fix_lint_baseline(shop).do()  # main() writes it, after the other repairs
    written = []
    repair.main(["--yes"], {"CRISSP_ROOT": str(shop)}, lint=lambda root, env: written.append(root))
    assert written == [shop.resolve()] and "  lint-base  no lint baseline" in capsys.readouterr().out
    monkeypatch.setattr(repair_baselines, "brought_in", lambda root: False)
    assert repair_baselines.fix_lint_baseline(shop) is None


class Shell:
    """subprocess.call standing in for bash running a ruff_check step: it writes the folder's baseline as the step
    would (lib/ruff_hold.py start, from an empty report), or fails."""

    def __init__(self, code: int = 0):
        self.code, self.calls = code, []

    def __call__(self, argv, cwd, env):
        self.calls.append((argv, cwd, env))
        if self.code == 0:
            ruff_hold.start([], Path(cwd), Path(env["CRISSP_ROOT"]))
        return self.code


def test_a_ruff_check_step_whose_folder_is_there_gets_its_baseline_as_its_step_runs(shop, capsys):
    """E11-F1-02: crissp's limits for readable code find the knots a backend already has; repair and crissp lint
    --baseline write the backend's baseline too, so an upgraded project stays green and its knots only go down."""
    (shop / "app/backend").mkdir(parents=True)
    assert lint_start.pending(shop) == ["app/frontend", "app/admin", "app/backend"]
    shell = Shell()
    assert lint_start.start(shop, env(shop), run=Npm(), which=lambda n: n, shell=shell) == 0
    argv, cwd, used = shell.calls[0]
    assert argv == ["bash", "-c", "ruff_check ."] and cwd == (shop / "app/backend").resolve()
    assert used["CRISSP_LINT_BASELINE"] == "1" and used["BASH_ENV"].endswith("lib/steps.sh")
    assert used["TOOLS"].endswith("testsuite/requirements.txt") and used["CRISSP_PYTHON"] == sys.executable
    assert "CRISSP_STAGED" not in used and "Backend lint: the lint baseline of app/backend" in capsys.readouterr().out
    assert lint_start.pending(shop) == []
    assert lint_ratchet.load(shop)["app/backend"] == {"functions": {}, "limits": {"functions": NOW}}
    assert lint_start.start(shop, env(shop), redo=True, run=Npm(), which=lambda n: n, shell=Shell(1)) == 1
    assert lint_start.pending(shop) == ["app/backend"]  # a lint that could not run wrote none


def test_a_step_that_cannot_start_has_failed_and_says_why(tmp_path, capsys):
    assert lint_start.shell(["true"], tmp_path, {"PATH": "/usr/bin:/bin"}) == 0
    assert lint_start.shell(["bash", "-c", "ruff_check ."], tmp_path, {"PATH": str(tmp_path)}) == 127
    assert "crissp lint: bash could not start" in capsys.readouterr().out


def test_a_folder_both_lints_hold_gets_each_part_of_its_baseline_on_its_own(shop):
    """A folder linted for its scripts and its Python: its files part and its functions part are written, and
    redone, each by its own step; one being there does not stand for the other."""
    steps = [*STEPS, {"key": "frontend-py", "label": "Frontend Python", "dir": "app/frontend", "run": "ruff_check ."}]
    (shop / "crissp/testsuite/suites.json").write_text(json.dumps({"product": "Shop", "steps": steps}))
    lint_ratchet.put(shop, "app/frontend", "files", {})
    lint_ratchet.put(shop, "app/frontend", "rules", sorted(lint_ratchet.TAKEN_IN))
    assert lint_start.pending(shop) == ["app/admin", "app/frontend"]
    assert lint_start.start(shop, env(shop), run=Npm(), which=lambda n: n, shell=Shell()) == 0
    assert lint_ratchet.load(shop)["app/frontend"].keys() == {"files", "functions", "rules", "limits"}
    assert lint_start.start(shop, env(shop), redo=True, run=Npm(), which=lambda n: n, shell=Shell(1)) == 1
    assert lint_start.pending(shop) == ["app/frontend"] and lint_ratchet.load(shop)["app/frontend"].keys() == {
        "files",
        "rules",
        "limits",
    }
    assert lint_ratchet.load(shop)["app/frontend"]["limits"] == {"files": NOW}  # a redo takes the part's record too


def test_an_upgrade_takes_the_new_rules_into_a_baseline_from_before_them_once(shop, capsys, monkeypatch):
    """E11-F1-06 (F-207): crissp repair --yes after an upgrade takes the findings of the rules the newer crissp brings
    into each frontend baseline written before them, once; the product stays green and they only go down."""
    old = Npm(found={"src/old.js": ["no-undef"]})
    assert lint_start.start(shop, env(shop), run=old, which=lambda n: n) == 0
    for key in ("app/frontend", "app/admin"):
        lint_ratchet.put(shop, key, "rules", None)  # written by a crissp from before readable code
    assert lint_start.untaken(shop) == ["app/frontend", "app/admin"]
    monkeypatch.setattr(repair_baselines, "brought_in", lambda root: True)
    assert "the lint baseline of app/frontend, app/admin was taken at looser limits or before the rules" in (
        repair_baselines.fix_lint_baseline(shop).what
    )
    upgraded = Npm(found={"src/old.js": ["no-undef", "no-nested-ternary"]})
    assert lint_start.start(shop, env(shop), run=upgraded, which=lambda n: n) == 0
    assert (
        "Frontend lint: what a newer crissp brings, into the lint baseline of app/frontend" in capsys.readouterr().out
    )
    held = lint_ratchet.load(shop)["app/frontend"]["files"]["src/old.js"]["rules"]
    assert held == {"no-nested-ternary": 1, "no-undef": 1} and lint_start.untaken(shop) == []
    again = Npm()
    assert lint_start.start(shop, env(shop), run=again, which=lambda n: n) == 0 and again.calls == []
    assert repair_baselines.fix_lint_baseline(shop) is None


def test_an_upgrade_to_stricter_limits_takes_each_part_in_once_and_stays_green(shop, capsys, monkeypatch):
    """E12-F1-06: crissp repair --yes after an upgrade to stricter limits takes the findings over them into each part
    taken at looser ones (a baseline without a record: the limits before E12-F1-04), once, and records the new limits."""
    (shop / "app/backend").mkdir(parents=True)
    assert lint_start.start(shop, env(shop), run=Npm(), which=lambda n: n, shell=Shell()) == 0
    for key in ("app/frontend", "app/admin", "app/backend"):
        lint_ratchet.put(shop, key, "limits", None)  # written before E12-F1-04
    assert lint_start.untaken(shop) == ["app/frontend", "app/admin", "app/backend"]
    monkeypatch.setattr(repair_baselines, "brought_in", lambda root: True)
    assert "the lint baseline of app/frontend, app/admin, app/backend was taken at looser limits" in (
        repair_baselines.fix_lint_baseline(shop).what
    )
    upgraded = Npm(found={"src/old.js": ["max-depth"]})
    assert lint_start.start(shop, env(shop), run=upgraded, which=lambda n: n, shell=Shell()) == 0
    said = capsys.readouterr().out
    assert "Backend lint: what a newer crissp brings, into the lint baseline of app/backend" in said
    folders = lint_ratchet.load(shop)
    assert folders["app/backend"]["limits"] == {"functions": NOW} and folders["app/admin"]["limits"] == {"files": NOW}
    assert folders["app/frontend"]["files"]["src/old.js"]["rules"] == {"max-depth": 1}
    assert lint_start.untaken(shop) == [] and repair_baselines.fix_lint_baseline(shop) is None
    again = Shell()
    assert lint_start.start(shop, env(shop), run=Npm(), which=lambda n: n, shell=again) == 0 and again.calls == []
