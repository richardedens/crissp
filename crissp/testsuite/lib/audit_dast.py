"""DAST of lib/audit.py: OWASP ZAP (the image pinned by digest) against the app (audit.dast). A canary first (a page
without any security header, served on this machine: ZAP must find something on it), then the baseline of every
target and, on a throwaway compose stack (removed afterwards with its volumes), the sign-in through first-run setup
and the API scan. Standard library only."""

import contextlib
import datetime
import http.server
import json
import os
import re
import secrets
import sys
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import NamedTuple

from audit_finding import Finding, Found
from audit_scan import scan_report  # the report with the accepted risks applied

ZAP = "ghcr.io/zaproxy/zaproxy:2.17.0@sha256:9624669db72f54d86c4b46a7064518bd9bf79d8c61a4c31befa9923489f328af"
RISK = {"3": "HIGH", "2": "MEDIUM", "1": "LOW", "0": "INFO"}  # ZAP's riskcode
LOCAL = re.compile(r"^(https?://)(localhost|127\.0\.0\.1)(?=[:/]|$)")


def reachable(url: str) -> bool:
    """Whether the app answers at all: any HTTP status is an answer; a refused connection is not."""
    if not url.startswith(("http://", "https://")):
        return False  # never a file: or another scheme, whatever suites.json says
    try:
        with urllib.request.urlopen(url, timeout=5):  # noqa: S310 — http(s) only, the project's own URL
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


def zap_rules(text: str) -> set[str]:
    """The ZAP rules a project's rules file (zap-baseline.py -c) makes FAIL: they block whatever their risk."""
    return {
        cols[0]
        for cols in (line.split("\t") for line in text.splitlines())
        if len(cols) > 1 and not cols[0].startswith("#") and cols[1].strip() == "FAIL"
    }


def from_zap(data: dict, target: str, fail: set[str]) -> list[dict]:
    """ZAP's alerts as findings, one per rule and site: a high or medium risk blocks, and a rule the project makes FAIL."""
    out = []
    for site in data.get("site", []):
        for a in site.get("alerts", []):
            severity = RISK.get(str(a.get("riskcode")), "UNKNOWN")
            uris = [i.get("uri", "") for i in a.get("instances", [])]
            name = a.get("alert") or a.get("name", "")
            out.append(
                Finding(
                    "zap",
                    target,
                    site.get("@name", target),
                    f"{a.get('count', len(uris))} URLs",
                    str(a.get("pluginid")),
                    severity,
                    "",
                    f"{name} (first at {uris[0]})" if uris else name,
                    severity in ("HIGH", "MEDIUM") or str(a.get("pluginid")) in fail,
                ).said()
            )
    return out


ZAP_SCANS = {"baseline": "zap-baseline.py", "api": "zap-api-scan.py"}
STACK = "crissp-dast"  # the throwaway stack's compose project: containers, networks and volumes of its own


class Zap(NamedTuple):
    """How a ZAP scan runs here: in the project, with the runner, the project's rules file (or None) and the platform
    (on Linux ZAP shares the host's network)."""

    root: Path
    run: Callable
    rules: Path | None
    platform: str


def _zap(zap: Zap, scan: list[str], auth=None) -> tuple[dict | None, str]:
    """One ZAP scan (["baseline", url] or ["api", definition, format]): its JSON report, or None and why."""
    kind, url, *more = scan
    with (
        tempfile.TemporaryDirectory(prefix="crissp-zap-") as work,
        tempfile.TemporaryDirectory(prefix="crissp-zap-auth-") as private,
    ):
        os.chmod(work, 0o777)  # noqa: S103 — a private temp folder that ZAP, its own user, writes into
        network = ["--network", "host"] if zap.platform.startswith("linux") else []
        seen = url if network else LOCAL.sub(r"\1host.docker.internal", url)
        args = ["-t", seen, *(["-f", *more] if more else []), "-J", "zap.json", "-I"]
        if zap.rules:
            (Path(work) / "rules.tsv").write_text(zap.rules.read_text())
            args += ["-c", "rules.tsv"]
        env = []
        if auth:  # the token in a private mode-600 file, never on a command line or in a log
            envfile = Path(private) / "auth.env"
            envfile.touch(mode=0o600)
            site = urllib.parse.urlsplit(seen).hostname
            envfile.write_text(
                f"ZAP_AUTH_HEADER={auth[0]}\nZAP_AUTH_HEADER_VALUE={auth[1]}\nZAP_AUTH_HEADER_SITE={site}\n"
            )
            env = ["--env-file", str(envfile)]
        code, out, err = zap.run(
            ["docker", "run", "--rm", *network, *env, "-v", f"{work}:/zap/wrk:rw", ZAP, ZAP_SCANS[kind], *args],
            zap.root,
        )
        report = Path(work) / "zap.json"
        if not report.is_file():
            return None, f"ZAP could not scan {url} (exit {code}): {(err or out).strip()[-300:]}"
        return json.loads(report.read_text()), ""


@contextlib.contextmanager
def canary_server():
    """A page without a single security header, served on this machine: ZAP must find something on it."""

    class Page(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # the name http.server calls
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            self.wfile.write(b"<!doctype html><title>crissp canary</title><p>No security header at all.")

        def log_message(self, *_):
            pass  # the scan's log stays the scan's

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/"
    finally:
        server.shutdown()
        server.server_close()


def _canary(zap: Zap, canary) -> str:
    """Why the scan would prove nothing, or "" when ZAP found the canary's missing headers (without the rules file)."""
    with canary() as url:
        report, why = _zap(zap._replace(rules=None), ["baseline", url])
    if report is None:
        return f"the canary: {why}"
    if not from_zap(report, url, set()):
        return "ZAP found nothing on the canary (a page without any security header): the scan proves nothing"
    return ""


def post_json(url: str, body: dict) -> dict:
    """POST body as JSON to the throwaway stack; its JSON answer ({} when it is empty)."""
    if not url.startswith(("http://", "https://")):
        raise ValueError(f"not an http(s) URL: {url}")
    request = urllib.request.Request(  # noqa: S310 — http(s) only, checked above
        url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST"
    )
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 — http(s) only, checked above
        text = answer.read()
    return json.loads(text) if text.strip() else {}


def _signin(base: str, signin: dict, post) -> tuple[tuple[str, str] | None, str]:
    """Sign in through the app's first-run setup (and its login): the header ZAP sends, or None and why."""
    password = secrets.token_urlsafe(24)  # a fresh stack, a fresh password: never stored, never said

    def body(step: dict) -> dict:
        return json.loads(json.dumps(step.get("body", {})).replace("{password}", password))

    try:
        answer = post(base + signin["setup"]["path"], body(signin["setup"]))
        if signin.get("login"):
            answer = post(base + signin["login"]["path"], body(signin["login"]))
    except (OSError, ValueError, KeyError) as e:
        return None, f"signing in through first-run setup failed: {e}"
    token: object = answer
    for part in signin.get("token", "access_token").split("."):
        token = token.get(part) if isinstance(token, dict) else None
    if not isinstance(token, str) or not token:
        return None, f"signing in through first-run setup gave no token at {signin.get('token', 'access_token')}"
    return (signin.get("header", "Authorization"), f"{signin.get('scheme', 'Bearer')} {token}".strip()), ""


class Stack(NamedTuple):
    """The throwaway stack: its compose file (None: none, the app that runs is scanned), run in the project."""

    root: Path
    run: Callable
    compose: Path | None


def _compose(stack: Stack, *args: str) -> tuple[int, str]:
    code, out, err = stack.run(["docker", "compose", "-p", STACK, "-f", str(stack.compose), *args], stack.root)
    return code, (err or out).strip()[-300:]


def _stack(stack: Stack, targets: list[str], reach, problems: list) -> bool:
    """The app to scan: a throwaway stack when there is a compose file (whether it was started), else the running app."""
    if stack.compose is None:
        down = [t for t in targets if not reach(t)]
        if down:
            problems.append(
                f"the app does not answer at {', '.join(down)}: start it first (docker compose up), or name its "
                "compose file in audit.dast.compose for a throwaway stack"
            )
        return False
    busy = [t for t in targets if reach(t)]
    if busy:
        problems.append(
            f"something already answers at {', '.join(busy)}: stop it (docker compose down); the scan starts a "
            "throwaway stack of its own"
        )
        return False
    code, said = _compose(stack, "up", "-d", "--build", "--wait")
    if code:
        problems.append(f"docker compose up could not start the throwaway stack (exit {code}): {said}")
    elif not all(reach(t) for t in targets):
        problems.append(f"the throwaway stack does not answer at {', '.join(t for t in targets if not reach(t))}")
    return True


def _place(root: Path, name: str | None, conf: dict, found: Found) -> Path | None:
    """A file audit.dast names, when it names one and it is there; else absent (missing: skip) or a problem."""
    if not name:
        return None
    if (root / name).is_file():
        return root / name
    (found.absent if conf.get("missing") == "skip" else found.problems).append(name)
    return None


def _setup(root: Path, dast: dict, conf: dict, found: Found) -> tuple[list[str], Path | None, Path | None]:
    """The targets, the rules file and the compose file; what is absent and the problems before anything runs."""
    targets = dast.get("targets", [])
    if not targets:
        found.absent.append("audit.dast.targets")
    found.problems += [f"not an http(s) URL: {t}" for t in targets if not t.startswith(("http://", "https://"))]
    rules = _place(root, dast.get("rules"), conf, found)
    compose = _place(root, dast.get("compose"), conf, found)
    if (dast.get("api") or dast.get("signin")) and compose is None and targets:
        found.problems.append(
            "the API scan and the sign-in run only against a throwaway stack: name its compose file in "
            "audit.dast.compose"
        )
    return targets, rules, compose


def _scans(zap: Zap, dast: dict, post, found: Found) -> None:
    """The baseline of every target and, on the throwaway stack, the sign-in and the API scan."""
    targets, auth = dast["targets"], None
    if dast.get("signin"):
        origin = urllib.parse.urlsplit(targets[0])
        auth, why = _signin(f"{origin.scheme}://{origin.netloc}", dast["signin"], post)
        if auth is None:
            found.problems.append(why)
            return
    fail = zap_rules(zap.rules.read_text()) if zap.rules else set()
    scans = [["baseline", t] for t in targets]
    if dast.get("api"):
        scans.append(["api", dast["api"]["definition"], dast["api"].get("format", "openapi")])
    for scan in scans:
        report, why = _zap(zap, scan, auth)
        if report is None:
            found.problems.append(why)
            continue
        found.findings.extend(from_zap(report, scan[1], fail))
        found.scanned.append(f"zap {scan[0]} {scan[1]}" + (" (signed in)" if auth else ""))


def _take_down(stack: Stack, found: Found) -> None:
    """The throwaway stack removed with its volumes; a problem when docker could not."""
    code, said = _compose(stack, "down", "-v", "--remove-orphans")
    if code:
        found.problems.append(f"docker compose down could not remove the throwaway stack (exit {code}): {said}")


class Probes(NamedTuple):
    """What the DAST scan asks of the world outside, each stood in by the tests (None: the real one): whether a URL
    answers (reach), the platform, how to POST to the app (post), and the canary's page (canary)."""

    reach: Callable | None = None
    platform: str = sys.platform
    post: Callable | None = None
    canary: Callable | None = None


def dast_all(root: Path, run, on: datetime.date, *, accepted: dict, conf: dict, probes: Probes | None = None) -> dict:
    """OWASP ZAP (pinned image) against the app: a canary first, then the baseline of every target and, on a
    throwaway compose stack (removed afterwards with its volumes), the sign-in and the API scan."""
    dast, probes, found = conf.get("dast") or {}, probes or Probes(), Found()
    targets, rules, compose = _setup(root, dast, conf, found)
    zap, stack = Zap(root, run, rules, probes.platform), Stack(root, run, compose)
    if targets and not found.problems:
        why = _canary(zap, probes.canary or canary_server)
        found.problems += [why] if why else []
    started = bool(targets) and not found.problems and _stack(stack, targets, probes.reach or reachable, found.problems)
    if targets and not found.problems:
        _scans(zap, dast, probes.post or post_json, found)
    if started:
        _take_down(stack, found)
    return scan_report("dast", found, on, accepted)
