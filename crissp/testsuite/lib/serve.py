"""The framework's one local server: the Tests dashboard and the UX suite side by side, in one look, kept current.

    python3 crissp/testsuite/lib/serve.py --port 8766      (crissp/test.sh --dashboard and crissp/ux.sh start it)

What it serves, only on 127.0.0.1:
- /dashboard/   the Tests dashboard (crissp/testsuite/dashboard): what the last runs proved, the backlog board. When the
                backlog, changes.json or a run's results are newer than the dashboard's data, the data is rebuilt
                (lib/collect.py) the moment the page asks for it: the page asks GET /dashboard/stamp every few seconds and
                reloads itself when the stamp changes, so a story moved on the board, a finding written or a check that
                finished shows up without anyone running anything. A change made while the data was being rebuilt is
                picked up by the next ask, and a rebuild that failed is said on the page (F-32).
- /workers      the workers page (dashboard/workers.html, E1-F1-04): this machine's CPUs and memory, and per step
                that runs (or ran) how its tests are spread over the workers; its data is /dashboard/workers.json
                (lib/workers.py state(), from results/timing), asked for every two seconds while the page is open.
- /activity     the Activity page (dashboard/activity.html, E3-F3-01): what this repository's Claude sessions, their
                orchestrator and their agents do now; its data is /dashboard/activity.json (lib/activity.py state(),
                from Claude Code's transcripts), asked for every two seconds while the page is open.
- /stages       the Stages page (dashboard/stages.html, F-130): where the work is in the six stages (Discover, Plan,
                Build, Verify, Review, Release) and how to ask Claude or Mistral Vibe to help with each; its data is
                /dashboard/stages.json (lib/stages.py state(), from the backlog, the certificate, git and the UX suite).
- /complexity   the Complexity page (dashboard/complexity.html, E11-F5-01): the functions too complex to keep, like
                SonarQube; its data is /dashboard/complexity.json (lib/complexity_page.py state(), from the quality step).
- /architecture the Architecture page (dashboard/architecture.html, E11-F7-04): the parts, their layers and how they
                call each other, drawn from the code and the tests; its data is /dashboard/architecture.json
                (lib/architecture_page.py state(): the map of the HEAD commit, lib/arch_cache.py).
- /secure       the page crissp secure opens (dashboard/secure.html, E12-F2-07): it registers the project's passkey,
                at http://localhost:<port> (WebAuthn's rp id); its POST /secure/begin and /secure/register, only from
                that origin, are lib/secure.py's.
- /results/     the project's run output: the dashboard's data (results/data.js, lib/collect.py), the Claude session
                pages (results/sessions/) and what the dashboard links to (screenshots).
- /look/        the shared look (crissp/look: the tokens, the font, the theme, the water).
- /ux/          the UX suite (crissp/uxsuite/api.py answers it: its page, its API, the team's designs), when the
                repository has one; its queue worker runs inside this server.
Nothing else of the repository. It never runs a test.
"""

import argparse
import functools
import http.server
import importlib.util
import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import activity
import architecture_page
import complexity_page
import project
import secure
import stages
import workers

ENGINE = Path(__file__).resolve().parent
PAGES = (
    "/workers",
    "/activity",
    "/stages",
    "/complexity",
    "/architecture",
    "/secure",
)  # /<page> → /dashboard/<page>.html
DATA = {"workers": workers, "activity": activity, "stages": stages}  # /dashboard/<page>.json: its module's state()
DATA |= {"complexity": complexity_page, "architecture": architecture_page}
SUITE = ENGINE.parent  # the engine's own files: the dashboard page (dashboard/), the look is crissp/look beside it
LOOK = SUITE.parent / "look"


def watched(root: Path) -> list[Path]:
    """What the dashboard shows: the backlog, the proof of every change, and the results of the last runs."""
    out = sorted((root / "crissp" / "backlog").rglob("*.md"))
    out += [root / "crissp" / "testsuite" / name for name in ("changes.json", "threats.json", "suites.json")]
    results = project.results(root)
    out += sorted(p for p in results.iterdir() if p.is_file()) if results.is_dir() else []
    head = root / ".git" / "logs" / "HEAD"  # every commit writes it: the board's moves get their commit (E3-F2-01)
    return out + ([head] if head.is_file() else [])


def newest(paths: list[Path]) -> float:
    return max((p.stat().st_mtime for p in paths if p.exists()), default=0.0)


class Live:
    """The dashboard's data, rebuilt when what it shows changed; one rebuild at a time."""

    def __init__(self, root: Path, rebuild) -> None:
        self.root, self.rebuild = root, rebuild
        self.secure = secure.Secure(root)  # crissp secure's routes: the challenges they gave live as long as the server
        self.data = project.results(root) / "data.js"
        self.lock = threading.Lock()
        self.seen: float | None = None  # the newest of what it shows when the data was last rebuilt here (F-32)
        self.error = ""  # why the last rebuild failed: the page says so instead of "live" (F-32)

    def built(self) -> float:
        return self.data.stat().st_mtime if self.data.exists() else 0.0

    def stamp(self) -> float:
        with self.lock:
            now = newest([p for p in watched(self.root) if p != self.data])
            # compared with what it saw as the rebuild began, not with data.js: a change made while collect.py ran is
            # older than the data.js it wrote, and would never be picked up (F-32)
            if now > (self.built() if self.seen is None else self.seen):
                try:
                    self.rebuild()
                    self.seen, self.error = now, ""
                except Exception as err:
                    # F-108: tried again once something changes, not on every request: a rebuild that cannot succeed
                    # ran collect.py each time the page (or the crissp tool) asked, and held every answer up
                    self.seen, self.error = now, str(err) or type(err).__name__
                    print(f"dashboard data not rebuilt: {self.error}", file=sys.stderr)
            return self.built()


UX_API = SUITE.parent / "uxsuite" / "api.py"


def load_ux(path: Path = UX_API):
    """The UX suite's request handler (crissp/uxsuite/api.py, beside this engine), or None without a UX suite. It works
    for the project CRISSP_ROOT names, as this server does."""
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location("crissp_uxsuite_api", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Handler(http.server.SimpleHTTPRequestHandler):
    live: Live
    look: Path
    pages: Path  # the dashboard page's files
    ux = None

    def translate_path(self, path: str) -> str:
        """/dashboard/ from the engine, /results/ from the project; nothing else is a file here."""
        path = path.split("?", 1)[0].split("#", 1)[0]
        for prefix, base in (("/dashboard/", self.pages), ("/results/", project.results(self.live.root))):
            if path.startswith(prefix):
                self.directory = str(base)
                return super().translate_path("/" + path[len(prefix) :])
        return str(self.pages / ".nothing-here")

    def _json(self, code: int, data: dict) -> None:
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/" or path in PAGES:
            self.send_response(302)
            self.send_header("Location", "/dashboard/" if path == "/" else f"/dashboard{path}.html")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        page = DATA.get(path.removeprefix("/dashboard/").removesuffix(".json")) if path.endswith(".json") else None
        if page:  # a page's data: workers, activity, stages, complexity, architecture
            self._json(200, page.state(self.live.root))
            return
        if path == "/dashboard/stamp":
            stamp = self.live.stamp()  # whose (F-09), and why it is not current when it is not (F-32)
            self._json(
                200,
                {
                    "stamp": stamp,
                    "root": str(self.live.root.resolve()),
                    "error": self.live.error,
                    "crissp": os.environ.get("CRISSP_VERSION", ""),  # F-170: an older crissp's server is restarted
                },
            )
            return
        if path.startswith("/look/"):
            self._look(path[len("/look/") :])
            return
        if path == "/ux" or path.startswith("/ux/"):
            self._ux("GET")
            return
        if path == "/results/data.js":
            self.live.stamp()  # a first load gets current data too
        super().do_GET()

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/ux" or path.startswith("/ux/"):
            self._ux("POST")
            return
        if path in secure.ROUTES:
            self._secure(path)
            return
        self._json(404, {"error": "not found"})

    def _secure(self, path: str) -> None:
        """crissp secure's routes, for its own page only (its origin on localhost): a passkey is registered here."""
        origin = f"http://{secure.RP_ID}:{self.server.server_address[1]}"
        size = int(self.headers.get("Content-Length") or 0)
        if self.headers.get("Origin") != origin:
            self._json(403, {"error": f"Only crissp's own page ({origin}) may ask this."})
            return
        if size > secure.MAX_BODY:
            self._json(413, {"error": "The request is too large."})
            return
        try:
            body = json.loads(self.rfile.read(size) or b"{}")
        except ValueError:
            self._json(400, {"error": "The request is no JSON."})
            return
        self._json(*self.live.secure.answer(path, body, origin))

    def _ux(self, method: str) -> None:
        if not self.ux:
            self._json(404, {"error": "this repository has no UX suite (crissp/uxsuite)"})
            return
        self.ux.handle(self, method)

    def _look(self, name: str) -> None:
        """One file of the shared look, nothing beside it."""
        file = (self.look / name).resolve()
        if file.parent != self.look.resolve() or not file.is_file():
            self._json(404, {"error": "not found"})
            return
        body = file.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(str(file)))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")  # the page always reads what is on disk now
        super().end_headers()

    def log_message(self, *args) -> None:  # quiet: the page asks every few seconds
        pass


def server(
    port: int, root: Path | None = None, *, suite: Path = SUITE, rebuild=None, ux=None, look: Path = LOOK
) -> http.server.ThreadingHTTPServer:
    """The server, not started yet, for the project at root (default: CRISSP_ROOT or the current directory). suite: where
    the dashboard page is (the engine's); ux: the UX suite's handler (by default the project's own, when it has one)."""
    root = root or project.root()
    live = Live(root, rebuild or collect)
    handler = type(
        "LiveHandler",
        (Handler,),
        {"live": live, "look": look, "pages": suite / "dashboard", "ux": load_ux() if ux is None else ux},
    )
    return http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(handler, directory=str(suite)))


def collect() -> None:
    """lib/collect.py, as crissp/test.sh runs it: the dashboard's data from the last runs and the backlog."""
    spec = importlib.util.spec_from_file_location("collect_for_the_live_dashboard", SUITE / "lib" / "collect.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.main()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the Tests dashboard and the UX suite and keep them current.")
    parser.add_argument("--port", type=int, default=8766)
    httpd = server(parser.parse_args(argv).port)
    ux = httpd.RequestHandlerClass.func.ux
    if ux is not None and hasattr(ux, "start_worker"):
        ux.start_worker()  # the UX team's queue: started from here, so it runs while the suite is open
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":  # pragma: no cover — run as a script by crissp/test.sh; main() is tested
    sys.exit(main())
