"""E11-F1-03: crissp's own JavaScript and CSS (lint/own_lint.py) are held by the lint ratchet, as a project's frontend
is: what the code had when the limits came is held, a new finding or a changed file is red, and the baseline only goes
down. The tools are stand-ins (test_frontend_lint.Npm); the lint step runs the real ones."""

import json
import sys
from pathlib import Path

from test_frontend_lint import Npm

TESTSUITE = Path(__file__).resolve().parents[1]
REPO = TESTSUITE.parents[1]
sys.path.insert(0, str(TESTSUITE / "lint"))
sys.path.insert(0, str(TESTSUITE / "lib"))
import baseline_limits
import lint_ratchet
import own_lint

FILES = {"js": ["look/look.js"], "css": ["look/look.css"]}


def files(kind: str, root: Path) -> list[str]:
    return FILES[kind]


def project(tmp_path: Path) -> Path:
    (tmp_path / "look").mkdir()
    (tmp_path / "look/look.js").write_text("(() => {})();\n")
    (tmp_path / "look/look.css").write_text("#top { color: red; }\n")
    return tmp_path


def lint(root: Path, found: dict, argv: list[str] | None = None, env: dict | None = None) -> int:
    return own_lint.main(argv or [], {"CRISSP_ROOT": str(root), **(env or {})}, run=Npm(found=found), files=files)


HELD = {"look/look.js": ["complexity", "no-nested-ternary"], "look/look.css": ["selector-max-id"]}


def test_without_a_baseline_every_finding_blocks_and_disable_comments_do_nothing(tmp_path, capsys):
    root = project(tmp_path)
    npm = Npm(found=HELD)
    assert own_lint.main([], {"CRISSP_ROOT": str(root)}, run=npm, files=files) == 1
    assert "Found 3 errors." in capsys.readouterr().out
    eslint, stylelint = npm.calls
    assert eslint[1][:3] == ["--config", str(TESTSUITE / "lint/eslint.config.js"), "--no-inline-config"]
    assert stylelint[1][:3] == ["--config", str(TESTSUITE / "lint/stylelint.config.mjs"), "--ignore-disables"]
    assert eslint[1][-1] == "look/look.js" and stylelint[1][-1] == "look/look.css" and eslint[2] == root


def test_the_baseline_holds_what_was_there_and_a_new_finding_is_red(tmp_path, capsys):
    root = project(tmp_path)
    assert lint(root, HELD, ["--baseline"]) == 0
    baseline = lint_ratchet.load(root)[own_lint.KEY]["files"]
    assert baseline["look/look.js"]["rules"] == {"complexity": 1, "no-nested-ternary": 1}
    assert lint(root, HELD) == 0
    assert "nothing blocks; 3 more known in the baseline" in capsys.readouterr().out
    assert lint(root, HELD | {"look/look.js": ["complexity", "complexity", "no-nested-ternary"]}) == 1
    assert "2 of complexity, the baseline allows 1" in capsys.readouterr().out
    (root / "look/look.css").write_text("#top { color: blue; }\n")
    assert lint(root, HELD) == 1
    assert "(a changed file is clean)" in capsys.readouterr().out


def test_the_baseline_is_written_once_and_only_goes_down(tmp_path, capsys):
    root = project(tmp_path)
    assert lint(root, HELD, ["--baseline"]) == 0
    assert lint(root, HELD, ["--baseline"]) == 1
    assert "has a baseline already, and it only shrinks" in capsys.readouterr().out
    assert lint(root, {"look/look.js": ["complexity"]}, env={"CRISSP_STAGED": str(root / "staged")}) == 0
    assert "look/look.css" in lint_ratchet.load(root)[own_lint.KEY]["files"]  # before a commit it is left as it is
    assert lint(root, {"look/look.js": ["complexity"]}) == 0
    shrunk = json.loads((root / lint_ratchet.BASELINE).read_text())["folders"]["."]["files"]
    assert shrunk == {"look/look.js": {"sha256": shrunk["look/look.js"]["sha256"], "rules": {"complexity": 1}}}


def test_a_tool_that_cannot_run_is_red_and_writes_no_baseline(tmp_path, capsys):
    root = project(tmp_path)
    npm = Npm(fail={"eslint"})
    assert own_lint.main(["--baseline"], {"CRISSP_ROOT": str(root)}, run=npm, files=files) == 1
    assert "eslint could not run" in capsys.readouterr().out
    assert not (root / lint_ratchet.BASELINE).exists()


def test_it_lints_the_files_lint_sh_lists_in_this_repository():
    assert own_lint.listed("js", REPO) and all(f.endswith((".js", ".mjs")) for f in own_lint.listed("js", REPO))
    assert "crissp/look/look.css" in own_lint.listed("css", REPO)


def test_it_says_how_to_use_it(capsys):
    assert own_lint.main(["--nonsense"], {}) == 2
    assert "usage" in capsys.readouterr().out


def test_crissp_s_own_files_take_in_its_stricter_limits_once_on_a_complete_run(tmp_path, capsys):  # E12-F1-06
    root = project(tmp_path)
    assert lint(root, HELD, ["--baseline"]) == 0
    lint_ratchet.put(root, own_lint.KEY, "limits", None)  # taken at the limits before E12-F1-04
    stricter = HELD | {"look/look.js": ["complexity", "complexity", "no-nested-ternary"]}
    staged = {"CRISSP_STAGED": str(root / "staged")}
    assert lint(root, stricter, env=staged) == 1  # before a commit nothing is taken in
    assert lint(root, stricter) == 0
    assert "took in 1 finding(s)" in capsys.readouterr().out  # one more complexity; the rest was held
    entry = lint_ratchet.load(root)[own_lint.KEY]
    assert entry["limits"] == {"files": baseline_limits.held(root)}
    assert entry["files"]["look/look.js"]["rules"] == {"complexity": 2, "no-nested-ternary": 1}  # as it is
    assert lint(root, stricter) == 0  # held now, and only once
    assert lint(root, HELD | {"look/look.js": ["complexity"] * 3}) == 1
