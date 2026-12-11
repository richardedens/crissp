"""The one pin (lib/pin.py, F-170): the crissp a project runs is the crissp==<version> in its .mcp.json; what runs
otherwise is said loudly, the newest on PyPI is asked at most once a day (never by a test: a stand-in), and no tracked
file names another crissp version than VERSION (this repository's own guard)."""

import http.server
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import pin

REPO = Path(__file__).resolve().parents[3]


def pinned(root: Path, version: str = "0.2.2") -> Path:
    (root / ".mcp.json").write_text(
        json.dumps({"mcpServers": {"crissp": {"command": "uvx", "args": [f"crissp=={version}", "mcp"]}}})
    )
    return root


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.mark.parametrize(
    "low, high",
    [
        ("0.2.9", "0.2.10"),
        ("0.2", "0.2.1"),
        ("1.0.dev1", "1.0a1"),
        ("1.0a1", "1.0a2"),
        ("1.0a2", "1.0b1"),
        ("1.0b1", "1.0rc1"),
        ("1.0rc1", "1.0"),
        ("1.0", "1.0.post1"),
        ("1.0.post1.dev1", "1.0.post1"),
        ("0.2.dev2", "0.2.dev10"),
        ("0.2.5", "0.2.5+devos.1"),  # F-197: a local version comes after its public one
        ("0.2.5+devos.1", "0.2.5+devos.2"),
        ("0.2.5+devos.9", "0.2.5+devos.10"),
        ("0.2.5+devos", "0.2.5+devos.1"),
        ("0.2.5+abc", "0.2.5+1"),  # PEP 440: a number segment sorts after a word
        ("0.2.5+devos.1", "0.2.6"),
    ],
)
def test_versions_compare_as_pep_440_orders_them(low, high):
    assert pin.order(low) < pin.order(high)


def test_what_is_no_version_has_no_order():
    assert pin.order("0+unknown") is None and pin.order(None) is None and pin.order("latest") is None
    assert pin.order("0.2") == pin.order("0.2.0")
    assert pin.order("0+unknown.1") is not None  # F-197: only the package's own "not installed" is no version
    assert pin.public("0.2.5+devos.1") == "0.2.5" and pin.public("0.2.5") == "0.2.5" and pin.public(None) is None


def test_a_local_build_of_the_pinned_crissp_is_said_plainly_not_warned_about(tmp_path):
    """F-197: 0.2.5+devos.1 installed as a uv tool satisfies `uvx crissp==0.2.5`: it is the pinned crissp, built
    locally, not "a newer crissp than the pin"; nor are the tools to be restarted for it."""
    root = pinned(tmp_path, "0.2.5")
    assert pin.warnings("0.2.5+devos.1", root) == []
    assert pin.warnings("0.2.5+devos.1", root, "0.2.5") == []  # nor older than the newest on PyPI
    assert "0.2.6 is the newest on PyPI" in pin.warnings("0.2.5+devos.1", root, "0.2.6")[0]
    assert pin.local_build("0.2.5+devos.1", root) == "a local build (0.2.5+devos.1) of the pinned 0.2.5"
    assert pin.local_build("0.2.5", root) is None and pin.local_build("0.2.6+x", root) is None
    assert pin.local_build("0.2.5+devos.1", tmp_path / "none") is None
    assert pin.restart("0.2.5+devos.1", root) is None
    assert pin.restart("0.2.4+devos.1", root).startswith("crissp was upgraded to 0.2.5")
    lines = pin.report("0.2.5+devos.1", "here", root, {}, newest="0.2.5").splitlines()
    assert "this is a local build (0.2.5+devos.1) of the pinned 0.2.5" in lines
    assert not [line for line in lines if line.startswith("!!")]


def test_a_local_pin_is_held_to_its_local_build(tmp_path):
    root = pinned(tmp_path, "0.2.5+devos.2")
    assert "an older crissp" in pin.warnings("0.2.5+devos.1", root)[0]
    assert "an older crissp" in pin.warnings("0.2.5", root)[0]
    assert pin.warnings("0.2.5+devos.2", root) == [] and pin.local_build("0.2.5+devos.2", root) is None


def test_the_pin_is_the_crissp_argument_in_mcp_json(tmp_path):
    assert pin.project_pin(tmp_path) is None  # no .mcp.json
    (tmp_path / ".mcp.json").write_text("not json")
    assert pin.project_pin(tmp_path) is None
    (tmp_path / ".mcp.json").write_text("[1]")
    assert pin.project_pin(tmp_path) is None
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"crissp": "uvx"}}))
    assert pin.project_pin(tmp_path) is None
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"crissp": {"args": "crissp==1"}}}))
    assert pin.project_pin(tmp_path) is None
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": {"crissp": {"args": ["-I", "server.py"]}}}))
    assert pin.project_pin(tmp_path) is None  # crissp's own checkout: no pin
    assert pin.project_pin(pinned(tmp_path)) == "0.2.2"


def test_the_newest_is_asked_once_a_day_and_remembered(tmp_path):
    env, asked = {"XDG_CACHE_HOME": str(tmp_path / "cache")}, []

    def fetch(url):
        asked.append(url)
        return "0.2.3"

    assert pin.latest(env, now=lambda: 1000.0, fetch=fetch) == "0.2.3"
    assert asked == [pin.PYPI]
    assert json.loads(pin.cache_file(env).read_text()) == {"version": "0.2.3", "at": 1000.0}
    assert pin.latest(env, now=lambda: 1000.0 + pin.DAY - 1, fetch=fetch) == "0.2.3" and len(asked) == 1
    assert pin.latest(env, now=lambda: 1000.0 + pin.DAY, fetch=lambda url: "0.2.4") == "0.2.4"  # a day later: asked


def test_without_an_answer_the_remembered_one_counts(tmp_path):
    env = {"XDG_CACHE_HOME": str(tmp_path), "CRISSP_PYPI_URL": "https://example.invalid/x"}

    def down(url):
        raise OSError("offline")

    assert pin.latest(env, fetch=down) is None  # nothing remembered
    pin.cache_file(env).parent.mkdir(parents=True)
    pin.cache_file(env).write_text('{"version": "0.2.1"}')  # no time: asked again
    assert pin.latest(env, now=lambda: 5.0, fetch=down) == "0.2.1"
    pin.cache_file(env).write_text(json.dumps({"version": "0.2.1", "at": 10.0}))
    assert pin.latest(env, now=lambda: 5.0, fetch=down) == "0.2.1"  # a clock that went back: asked again


def test_offline_never_asks_and_an_unwritable_cache_is_no_error(tmp_path):
    def never(url):
        raise AssertionError("asked")

    assert pin.latest({"CRISSP_OFFLINE": "1"}, fetch=never) is None
    blocked = tmp_path / "file"
    blocked.write_text("")
    assert pin.latest({"XDG_CACHE_HOME": str(blocked)}, fetch=lambda url: "0.2.3") == "0.2.3"


def test_the_cache_is_under_home_without_xdg(tmp_path):
    assert pin.cache_file({"HOME": str(tmp_path)}) == tmp_path / ".cache" / "crissp" / "latest.json"


class PyPI(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"info": {"version": "9.9.9"}}).encode()
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def test_pypi_is_asked_over_https_or_a_local_stand_in_only():
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), PyPI)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        assert pin.ask_pypi(f"http://127.0.0.1:{httpd.server_address[1]}/pypi/crissp/json") == "9.9.9"
    finally:
        httpd.shutdown()
    with pytest.raises(ValueError, match="not https"):
        pin.ask_pypi("http://pypi.org/pypi/crissp/json")


def test_an_older_or_newer_crissp_than_the_pin_is_said(tmp_path):
    root = pinned(tmp_path)
    assert pin.warnings("0.2.2", root) == []
    older = pin.warnings("0.2.0", root)
    assert len(older) == 1 and "crissp 0.2.0 is running, but this project pins crissp==0.2.2" in older[0]
    assert pin.UPGRADE in older[0] and "an older crissp" in older[0]
    newer = pin.warnings("0.2.3", root)
    assert "a newer crissp than the pin" in newer[0]
    assert pin.warnings("0+unknown", root, "0.2.3") == []  # a checkout never installed: nothing to compare


def test_an_older_crissp_than_the_newest_is_said(tmp_path):
    said = pin.warnings("0.2.2", tmp_path, "0.2.3")
    assert len(said) == 1 and "crissp 0.2.3 is the newest on PyPI; this is 0.2.2" in said[0]
    assert "uvx --refresh crissp@latest" in said[0]
    assert pin.warnings("0.2.3", tmp_path, "0.2.3") == [] and pin.warnings("0.2.3", tmp_path, None) == []
    assert pin.loud(["a", "b"]) == "!! crissp: a\n!! crissp: b\n" and pin.loud([]) == ""


def test_the_tools_say_to_restart_when_the_pin_moved_after_they_started(tmp_path):
    root = pinned(tmp_path, "0.2.3")
    said = pin.restart("0.2.2", root)
    assert said.startswith("crissp was upgraded to 0.2.3 (.mcp.json), but these crissp tools are still 0.2.2")
    assert "/mcp" in said and "restart Vibe" in said
    assert pin.restart("0.2.4", root).startswith("crissp was moved back to 0.2.3")
    assert pin.restart("0.2.3", root) is None
    assert pin.restart(None, root) is None and pin.restart("0.2.2", tmp_path / "none") is None


def test_pins_that_disagree_are_listed_per_file_with_the_repair_to_run(tmp_path):
    """F-202: when the pins disagree, what is said names each file with its pin and ends with the exact repair."""
    root = pinned(tmp_path, "0.2.5+devos.1")
    assert pin.pins(root) == {".mcp.json": ["0.2.5+devos.1"]} and pin.disagreement(root) is None
    (root / ".vibe").mkdir()
    (root / ".vibe/config.toml").write_text('args = ["crissp==0.2.5", "mcp"]\n')
    (root / ".codex").mkdir()
    (root / ".codex/hooks.json").write_text('{"command": "/opt/homebrew/bin/uvx crissp==0.2.5 guard"}\n')
    (root / ".codex/notes.md").write_text("crissp==0.1.0\n")  # not a settings file
    (root / ".claude").mkdir()
    (root / ".claude/settings.json").write_text('{"command": "uvx crissp@latest guard"}\n')  # names no version
    said = pin.disagreement(root)
    assert said == (
        "the crissp pins disagree: .codex/hooks.json: 0.2.5, .mcp.json: 0.2.5+devos.1, .vibe/config.toml: 0.2.5. "
        "Run `uvx crissp@0.2.5+devos.1 repair --yes`: it moves every pin to that crissp."
    )
    assert said in pin.warnings("0.2.5+devos.1", root)
    assert pin.restart("0.2.4", root).endswith(said)
    assert f"!! {said}" in pin.report("0.2.5+devos.1", "here", root, {}, newest=None).splitlines()
    (root / ".codex/hooks.json").write_bytes(b"\xff\xfe crissp==0.2.5")  # unreadable: no pin
    (root / ".vibe/config.toml").write_text('args = ["crissp==0.2.5+devos.1", "crissp==0.2.5+devos.1"]\n')
    assert pin.disagreement(root) is None and pin.pins(tmp_path / "none") == {}


def test_stray_versions_and_unpinned_uvx_are_found_outside_the_history(tmp_path):
    files = {
        "README.md": "Run `uvx crissp init`, or uvx crissp@latest init, or uvx crissp==0.2.3 check.\n",
        "deploy.sh": "exec uvx crissp==0.2.0 deploy\nC.R.I.S.S.P. 0.1.9 for shop\ncrissp v0.2.1, crissp 0.2.3\n",
        "site/index.html": "crissp@0.1.9 and crissp==<version> and crissp 3 apples\n",
        "CHANGELOG.md": "crissp==0.1.9\n",
        "crissp/backlog/PLAN.md": "crissp==0.1.9\n",
        "crissp/testsuite/tests/test_x.py": "crissp==0.1.9\n",
        "app/package-lock.json": "crissp 0.1.9\n",
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text)
    (tmp_path / "logo.png").write_bytes(b"\xff\xfe crissp==0.1.9")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    assert pin.strays(tmp_path, "0.2.3") == [
        "README.md:1: an unpinned `uvx crissp <command>` (uvx runs what it cached)",
        "deploy.sh:1: crissp 0.2.0, not 0.2.3",
        "deploy.sh:2: crissp 0.1.9, not 0.2.3",
        "deploy.sh:3: crissp 0.2.1, not 0.2.3",
        "site/index.html:1: crissp 0.1.9, not 0.2.3",
    ]
    assert pin.strays(tmp_path, "0.2.3", ["missing.md"]) == []


def test_a_local_version_is_one_version_and_its_public_one_is_another(tmp_path):
    """F-197: crissp==0.2.5+devos.1 is one version (before, the guard read 0.2.5 out of it)."""
    (tmp_path / "Dockerfile").write_text("crissp==0.2.5+devos.1 and crissp 0.2.5+devos.1\ncrissp==0.2.5\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    assert pin.strays(tmp_path, "0.2.5+devos.1") == ["Dockerfile:2: crissp 0.2.5, not 0.2.5+devos.1"]
    assert pin.strays(tmp_path, "0.2.5") == ["Dockerfile:1: crissp 0.2.5+devos.1, not 0.2.5"]


def test_no_git_and_large_files_are_nothing_to_scan(tmp_path, monkeypatch):
    assert pin.tracked(tmp_path) == []  # no repository
    (tmp_path / "big").write_text("crissp==0.1.9")
    monkeypatch.setattr(pin, "BIG", 3)
    assert pin.text_of(tmp_path / "big") is None

    def gone(*a, **k):
        raise OSError("no git")

    monkeypatch.setattr(pin.subprocess, "run", gone)
    assert pin.tracked(tmp_path) == []


def crissp_on(folder: Path, says: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "crissp"
    path.write_text(f"#!/bin/sh\necho '{says}'\n")
    path.chmod(0o755)
    return path


def test_every_other_crissp_on_path_is_named(tmp_path):
    old = crissp_on(tmp_path / "local", "crissp 0.1.9")
    same = crissp_on(tmp_path / "uv", "crissp 0.2.3")
    mute = crissp_on(tmp_path / "mute", "")
    (tmp_path / "dir" / "crissp").mkdir(parents=True)  # a folder named crissp
    path = os.pathsep.join(
        [
            "",
            str(tmp_path / "dir"),
            str(old.parent),
            str(old.parent),
            str(same.parent),
            str(mute.parent),
            str(tmp_path / "none"),
        ]
    )
    assert pin.others({"PATH": path}, "0.2.3") == [(str(old), "crissp 0.1.9"), (str(mute), "no answer to --version")]
    assert pin.others({}, "0.2.3") == []

    def broken(*a, **k):
        raise subprocess.TimeoutExpired("crissp", 10)

    assert pin.others({"PATH": str(old.parent)}, "0.2.3", run=broken) == [(str(old), "no answer to --version")]


def test_the_report_names_the_pin_the_newest_and_the_others(tmp_path):
    old = crissp_on(tmp_path / "local", "crissp 0.1.9")
    (tmp_path / "shop").mkdir()
    root = pinned(tmp_path / "shop", "0.2.2")
    text = pin.report("0.2.3", "/usr/bin/python3", root, {"PATH": str(old.parent)}, newest="0.2.3")
    lines = text.splitlines()
    assert lines[0] == "crissp 0.2.3 (running: /usr/bin/python3)"
    assert lines[1] == f"project pin: crissp==0.2.2 in {root / '.mcp.json'}"
    assert lines[2] == "newest on PyPI: 0.2.3"
    assert lines[3].startswith(f"another crissp on PATH: {old} says 'crissp 0.1.9'")
    assert lines[4].startswith("!! crissp 0.2.3 is running, but this project pins crissp==0.2.2")
    assert lines[-1] == f"The one upgrade, in every project: {pin.UPGRADE} (moves the pin and every copy of it)."
    bare = pin.report("0.2.3", "here", tmp_path / "none", {}, newest=None).splitlines()
    assert bare[1] == f"project pin: none in {tmp_path / 'none' / '.mcp.json'}" and bare[2].startswith(
        "newest on PyPI: not"
    )


def test_this_repository_names_no_other_crissp_version():
    """F-170, the CI guard: outside the history and the tests' fixtures, every tracked file names only the crissp in
    VERSION, and no `uvx crissp <command>` runs whatever uvx cached."""
    assert pin.strays(REPO, (REPO / "VERSION").read_text().strip()) == []
