"""The one local server (lib/serve.py): the Tests dashboard and the UX suite in one look. The dashboard's data is rebuilt
when the backlog, changes.json or a run's results are newer than it, the page learns that from /dashboard/stamp, and a
failed rebuild keeps the last good data; /ux goes to the UX suite; nothing else of the repository is served."""

import importlib.util
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

SERVE = Path(__file__).resolve().parents[1] / "lib" / "serve.py"
REPO = SERVE.parents[3]
sys.path.insert(0, str(SERVE.parent))
spec = importlib.util.spec_from_file_location("serve_under_test", SERVE)
sv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sv)


@pytest.fixture
def world(tmp_path):
    """A product (its backlog, changes.json, results) and an engine (the dashboard page, the look) apart from it."""
    root = tmp_path / "repo"
    (root / "crissp" / "backlog" / "done").mkdir(parents=True)
    (root / "crissp" / "backlog" / "E1-quality.md").write_text("# E1 · Quality\n")
    (root / "crissp" / "testsuite").mkdir()
    (root / "crissp" / "testsuite" / "changes.json").write_text('{"changes": []}')
    engine = tmp_path / "engine"
    (engine / "dashboard").mkdir(parents=True)
    (engine / "dashboard" / "index.html").write_text('<a id="sessions"></a>')
    (engine / "lib").mkdir()
    (engine / "lib" / "serve.py").write_text("secret = 1\n")
    (tmp_path / "look").mkdir()
    (tmp_path / "look" / "look.css").write_text(":root{}")
    (tmp_path / "secret.txt").write_text("not served")
    return root, engine, tmp_path / "look"


def _age(path: Path, seconds: float) -> None:
    t = time.time() - seconds
    os.utime(path, (t, t))


def _builder(root: Path, calls: list):
    def rebuild():
        calls.append(1)
        data = root / "crissp" / "testsuite" / "results" / "data.js"
        data.parent.mkdir(parents=True, exist_ok=True)
        data.write_text(f'window.SUITE = {{"build": {len(calls)}}};\n')

    return rebuild


def test_what_the_dashboard_shows_is_watched(world):
    root, _, _ = world
    assert [p.name for p in sv.watched(root)] == ["E1-quality.md", "changes.json", "threats.json", "suites.json"]
    results = root / "crissp" / "testsuite" / "results"
    (results / "sessions").mkdir(parents=True)
    (results / "gate.json").write_text("{}")
    (results / "sessions" / "a.html").write_text("")  # only the results themselves, not the pages made from them
    (root / "crissp" / "backlog" / "done" / "FINDINGS.md").write_text("")
    names = [str(p.relative_to(root)) for p in sv.watched(root)]
    assert "crissp/testsuite/results/gate.json" in names and "crissp/backlog/done/FINDINGS.md" in names
    assert not any("sessions" in n for n in names)
    assert sv.newest([]) == 0.0 and sv.newest([root / "missing"]) == 0.0
    (root / ".git" / "logs").mkdir(parents=True)
    (root / ".git" / "logs" / "HEAD").write_text(
        ""
    )  # E3-F2-01: a commit moves "not committed" on the board to its commit
    assert ".git/logs/HEAD" in [str(p.relative_to(root)) for p in sv.watched(root)]


def test_the_data_is_rebuilt_only_when_what_it_shows_changed(world):
    root, _, _ = world
    calls = []
    live = sv.Live(root, _builder(root, calls))
    assert live.built() == 0.0
    first = live.stamp()
    assert calls == [1] and first > 0  # no data yet: built
    assert live.stamp() == first and calls == [1]  # nothing changed (the data itself is a result, but not a reason)
    _age(live.data, 60)
    (root / "crissp" / "backlog" / "E1-quality.md").write_text("# E1 · Quality\n### E1-01 · The gate   [review] [M]\n")
    assert live.stamp() != first and calls == [1, 1]  # a story moved: rebuilt, a new stamp


def test_a_failed_rebuild_keeps_the_last_good_data(world, capsys):
    root, _, _ = world
    live = sv.Live(root, None)
    live.data.parent.mkdir(parents=True)
    live.data.write_text("window.SUITE = {};\n")
    _age(live.data, 60)

    def broken():
        raise ValueError("changes.json is not JSON")

    live.rebuild = broken
    before = live.built()
    assert live.stamp() == before and live.data.read_text() == "window.SUITE = {};\n"
    assert "dashboard data not rebuilt: changes.json is not JSON" in capsys.readouterr().err
    tries = []
    live.rebuild = lambda: tries.append(1) or broken()
    assert live.stamp() == before and tries == []  # F-108: not tried again on every request while nothing changed …
    (root / "crissp/testsuite/changes.json").write_text("{}")
    assert live.stamp() == before and tries == [1]  # … but again once something did


def test_a_change_made_while_the_data_is_rebuilt_is_not_missed(world):
    """F-32: a finding written or a run that ended while collect.py was busy is older than the data.js it then wrote;
    compared with data.js it was never seen, and the dashboard stayed behind until the next change."""
    root, _, _ = world
    findings = root / "crissp" / "backlog" / "FINDINGS.md"
    findings.write_text("| F-01 | here | old | x |\n")
    for p in sv.watched(root):
        if p.exists():
            _age(p, 120)
    calls = []
    build = _builder(root, calls)

    def slow():  # the first rebuild: a finding lands while it runs, before the data is written
        if not calls:
            findings.write_text("| F-01 | here | old | x |\n| F-02 | there | new | y |\n")
            _age(findings, 30)  # it landed during the rebuild: newer than what was read, older than the data.js written
        build()

    live = sv.Live(root, slow)
    first = live.stamp()
    assert calls == [1] and sv.newest([findings]) < live.built()
    assert live.stamp() != first and calls == [1, 1]  # seen: rebuilt, with the new finding in
    assert live.stamp() == live.built() and calls == [1, 1]  # and nothing more after that


def test_a_failed_rebuild_is_said_on_the_page(world):
    """F-32: the page says live while its data no longer is; the stamp carries why the data was not rebuilt."""
    root, _, _ = world
    httpd, base, _ = _serve(world, FakeUx())
    try:
        assert json.loads(_get(base + "/dashboard/stamp")[2])["error"] == ""
        live = httpd.RequestHandlerClass.func.live
        build = live.rebuild

        def broken():
            raise ValueError("changes.json is not JSON")

        live.rebuild = broken
        _age(root / "crissp/testsuite/results/data.js", 60)
        (root / "crissp/testsuite/changes.json").write_text("{")
        assert json.loads(_get(base + "/dashboard/stamp")[2])["error"] == "changes.json is not JSON"
        live.rebuild = lambda: (_ for _ in ()).throw(RuntimeError())
        (root / "crissp/testsuite/changes.json").write_text("{ ")  # F-108: tried again once something changed
        assert live.stamp() and live.error == "RuntimeError"  # a reason without words still names itself
        live.rebuild = build
        (root / "crissp/testsuite/changes.json").write_text("{}")
        assert json.loads(_get(base + "/dashboard/stamp")[2])["error"] == ""  # rebuilt: current again
    finally:
        httpd.shutdown()
        httpd.server_close()


class FakeUx:
    """The UX suite's handler, stood in: answers every request with what it was asked."""

    def __init__(self):
        self.seen, self.started = [], 0

    def handle(self, handler, method):
        self.seen.append((method, handler.path))
        body = json.dumps({"ux": method, "path": handler.path}).encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    def start_worker(self):
        self.started += 1


def _serve(world, ux):
    root, engine, look = world
    calls = []
    httpd = sv.server(0, root, suite=engine, rebuild=_builder(root, calls), ux=ux, look=look)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}", calls


def _get(url: str, data: bytes | None = None) -> tuple[int, dict, bytes]:
    class Stay(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    try:
        with urllib.request.build_opener(Stay).open(urllib.request.Request(url, data=data)) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def test_one_server_serves_the_dashboard_its_data_the_look_and_the_ux_suite(world):
    root, _, _ = world
    ux = FakeUx()
    httpd, base, calls = _serve(world, ux)
    try:
        code, headers, body = _get(base + "/results/data.js")  # a first load builds the data first
        assert code == 200 and body == b'window.SUITE = {"build": 1};\n' and headers["Cache-Control"] == "no-store"
        code, headers, body = _get(base + "/dashboard/stamp?t=1")
        first = json.loads(body)["stamp"]
        assert json.loads(body)["root"] == str(root.resolve())  # F-09: the stamp says whose dashboard this is
        assert json.loads(body)["crissp"] == os.environ.get("CRISSP_VERSION", "")  # F-170: and which crissp serves it
        assert headers["Content-Type"] == "application/json" and calls == [1]
        _age(root / "crissp/testsuite/results/data.js", 60)
        (root / "crissp/testsuite/changes.json").write_text('{"changes": [{"id": "F-27"}]}')  # a change recorded
        assert json.loads(_get(base + "/dashboard/stamp")[2])["stamp"] != first and calls == [1, 1]
        assert b'id="sessions"' in _get(base + "/dashboard/")[2]  # the page itself, from the engine
        code, headers, _ = _get(base + "/")
        assert code == 302 and headers["Location"] == "/dashboard/"
        code, headers, body = _get(base + "/look/look.css")
        assert code == 200 and body == b":root{}" and headers["Content-Type"] == "text/css"
        assert _get(base + "/ux/api/state?x=1")[2] == b'{"ux": "GET", "path": "/ux/api/state?x=1"}'
        assert json.loads(_get(base + "/ux/api/verdict", b"{}")[2]) == {"ux": "POST", "path": "/ux/api/verdict"}
        assert _get(base + "/ux")[0] == 200 and ux.seen[-1] == ("GET", "/ux")
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert httpd.server_address[0] == "127.0.0.1"  # never on another interface


@pytest.mark.parametrize(
    "path",
    [
        "/lib/serve.py",
        "/../secret.txt",
        "/look/../secret.txt",
        "/look/missing.css",
        "/dashboard/../lib/serve.py",
        "/results/../suites.json",
        "/crissp/backlog/E1-quality.md",
    ],
)
def test_nothing_else_of_the_repository_is_served(world, path):
    httpd, base, _ = _serve(world, FakeUx())
    try:
        code, _, body = _get(base + path)
        assert code == 404 and b"secret" not in body
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_without_a_ux_suite_ux_is_not_found_and_other_posts_are_refused(world):
    httpd, base, _ = _serve(world, False)
    try:
        code, _, body = _get(base + "/ux/")
        assert code == 404 and b"has no UX suite" in body
        assert _get(base + "/ux/api/verdict", b"{}")[0] == 404
        assert _get(base + "/dashboard/stamp", b"{}")[0] == 404
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_ux_suite_is_the_one_beside_this_engine(tmp_path):
    assert sv.load_ux(tmp_path / "none.py") is None
    real = sv.load_ux()
    assert sv.UX_API == REPO / "crissp/uxsuite/api.py" and callable(real.handle) and callable(real.start_worker)


def test_by_default_it_rebuilds_with_collect_for_the_project_it_is_given(tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "collect.py").write_text(
        "from pathlib import Path\n\ndef main():\n    (Path(__file__).parent / 'ran').write_text('yes')\n"
    )
    monkeypatch.setattr(sv, "SUITE", tmp_path)
    sv.collect()
    assert (lib / "ran").read_text() == "yes"
    monkeypatch.setenv("CRISSP_ROOT", str(tmp_path))
    httpd = sv.server(0, ux=False)
    try:
        live = httpd.RequestHandlerClass.func.live
        assert live.rebuild is sv.collect and live.root == tmp_path.resolve()
    finally:
        httpd.server_close()


def test_main_serves_until_stopped_and_starts_the_ux_queue(monkeypatch):
    seen = {}
    ux = FakeUx()

    class Fake:
        RequestHandlerClass = type("H", (), {"func": type("F", (), {"ux": ux})})

        def serve_forever(self):
            raise KeyboardInterrupt

        def server_close(self):
            seen["closed"] = True

    monkeypatch.setattr(sv, "server", lambda port: seen.setdefault("port", port) and Fake())
    assert sv.main(["--port", "9123"]) == 0 and seen == {"port": 9123, "closed": True} and ux.started == 1
    Fake.RequestHandlerClass.func.ux = None
    assert sv.main([]) == 0 and seen["port"] == 9123  # no UX suite: nothing to start


def test_workers_is_the_page_and_its_data_is_this_machine_and_this_project_s_runs(world, monkeypatch):  # E1-F1-04
    _, engine, _ = world
    (engine / "dashboard" / "workers.html").write_text("<title>Workers</title>")
    found = {"cpus": 4, "cpu_from": "os.process_cpu_count", "memory_mb": 8192, "available_mb": 4096, "memory_from": "x"}
    monkeypatch.setattr(sv.workers, "machine", lambda: found)
    monkeypatch.delenv("CRISSP_WORKERS", raising=False)
    httpd, base, _ = _serve(world, False)
    try:
        code, headers, _ = _get(base + "/workers")
        assert code == 302 and headers["Location"] == "/dashboard/workers.html"
        assert _get(base + "/dashboard/workers.html")[2] == b"<title>Workers</title>"
        code, headers, body = _get(base + "/dashboard/workers.json?t=2")
        state = json.loads(body)
        assert code == 200 and headers["Content-Type"] == "application/json" and headers["Cache-Control"] == "no-store"
        assert state["machine"] == found and state["would"]["workers"] == 3 and state["steps"] == []
        assert state["product"] == "repo"  # no suites.json: the folder's name
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_activity_is_the_page_and_its_data_is_this_project_s_live_sessions(world, monkeypatch):  # E3-F3-01
    root, engine, _ = world
    (engine / "dashboard" / "activity.html").write_text("<title>Activity</title>")
    asked = []
    monkeypatch.setattr(sv.activity, "state", lambda r: asked.append(r) or {"sessions": [], "now": 1.0})
    httpd, base, _ = _serve(world, False)
    try:
        code, headers, _ = _get(base + "/activity")
        assert code == 302 and headers["Location"] == "/dashboard/activity.html"
        assert _get(base + "/dashboard/activity.html")[2] == b"<title>Activity</title>"
        code, headers, body = _get(base + "/dashboard/activity.json")
        assert (
            code == 200 and headers["Cache-Control"] == "no-store" and json.loads(body) == {"sessions": [], "now": 1.0}
        )
        assert asked == [root]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_stages_is_the_page_and_its_data_is_where_the_work_is(world, monkeypatch):  # F-130
    root, engine, _ = world
    (engine / "dashboard" / "stages.html").write_text("<title>Stages</title>")
    asked = []
    monkeypatch.setattr(sv.stages, "state", lambda r: asked.append(r) or {"current": "plan", "stages": []})
    httpd, base, _ = _serve(world, False)
    try:
        code, headers, _ = _get(base + "/stages")
        assert code == 302 and headers["Location"] == "/dashboard/stages.html"
        assert _get(base + "/dashboard/stages.html")[2] == b"<title>Stages</title>"
        code, headers, body = _get(base + "/dashboard/stages.json")
        assert code == 200 and headers["Cache-Control"] == "no-store" and json.loads(body)["current"] == "plan"
        assert asked == [root]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_complexity_is_the_page_and_its_data_is_what_the_quality_step_measured(world, monkeypatch):  # E11-F5-01
    root, engine, _ = world
    (engine / "dashboard" / "complexity.html").write_text("<title>Complexity</title>")
    asked = []
    monkeypatch.setattr(sv.complexity_page, "state", lambda r: asked.append(r) or {"quality": True, "candidates": []})
    httpd, base, _ = _serve(world, False)
    try:
        code, headers, _ = _get(base + "/complexity")
        assert code == 302 and headers["Location"] == "/dashboard/complexity.html"
        assert _get(base + "/dashboard/complexity.html")[2] == b"<title>Complexity</title>"
        code, headers, body = _get(base + "/dashboard/complexity.json?t=1")
        assert code == 200 and headers["Cache-Control"] == "no-store" and json.loads(body)["quality"] is True
        assert asked == [root]
        assert _get(base + "/dashboard/nothing.json")[0] == 404  # a .json that is no page's data: a file, or nothing
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_architecture_is_the_page_and_its_data_is_the_map_of_the_commit(world, monkeypatch):  # E11-F7-04
    root, engine, _ = world
    (engine / "dashboard" / "architecture.html").write_text("<title>Architecture</title>")
    asked = []
    monkeypatch.setattr(sv.architecture_page, "state", lambda r: asked.append(r) or {"map": None})
    httpd, base, _ = _serve(world, False)
    try:
        code, headers, _ = _get(base + "/architecture")
        assert code == 302 and headers["Location"] == "/dashboard/architecture.html"
        assert _get(base + "/dashboard/architecture.html")[2] == b"<title>Architecture</title>"
        code, _, body = _get(base + "/dashboard/architecture.json")
        assert code == 200 and json.loads(body) == {"map": None} and asked == [root]
    finally:
        httpd.shutdown()
        httpd.server_close()
