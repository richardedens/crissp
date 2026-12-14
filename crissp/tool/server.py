"""crissp: the way of working as an MCP server, so Claude asks for the few lines it needs instead of reading whole files.

Local (stdio), standard library only; registered for Claude Code in .mcp.json at the repository root. It reads and
writes the same files people read (crissp/backlog/, VERSION, the release certificate), so it never knows more or other
than the repository says, and what it writes is plain Markdown in the backlog's own format, reviewed like any change.

Tools
- brief     where the work stands: version, commit, certificate, items doing / in review / next, open decisions, the
            number of open findings. Small enough to load at the start of every session.
- stage     where the work is in the six stages (Discover, Plan, Build, Verify, Review, Release; F-130), read from the
            backlog, the certificate, git and the UX suite (crissp/testsuite/lib/stages.py, the Stages page's own logic);
            with a stage, what is in it and what to do to help the product owner with it.
- backlog   exactly what is asked: one finding, decision, epic, feature or PBI by its id (F-12, D-05, E8, E8-F1,
            E8-F1-01), the features and PBIs with a status, or the open findings or decisions.
- finding   writes a new finding (the next F-number) into FINDINGS.md.
- decision  writes a new open decision (the next D-number), or records one the product owner took.
- epic      writes a new epic: its own file E<n>-<slug>.md under the next number, listed in the backlog's README.
- feature   writes a new feature into an open epic (E8-F1, the epic's next feature number, status todo).
- item      writes a new PBI (backlog item) into a feature (E8-F1-01, the feature's next number, status todo), or moves a
            PBI or a feature to another status. Never to done: only the product owner accepts, and done work moves to
            done/.
- amend     proposes a change to a PBI (crissp/testsuite/lib/backlog_amend.py); only the product owner applies it, with
            crissp approve amendment, and until then the PBI does not move to review.
The backlog is three levels: epic (E8) → feature (E8-F1) → PBI (E8-F1-01). Items from before features (E1-01) are read
and moved as they are until they are regrouped.
- run       starts a check: check (what changed) or check-all (the full run, the product owner's to start unless they ask)
            in the background, or answers at once: check-plan, deploy-plan, ux-status (what the UX team does and
            waits for). Never a deploy: that stays in the product owner's terminal; never a UX round: those cost tokens
            and are the product owner's to ask for (crissp/ux.sh). The server reaps every check it started the moment
            it ends (F-31: no zombie); wait for the result with status, never on the pid.
- status    how the checks started with run are doing: running or finished, the exit code, the last lines of the log;
            with wait, it answers once the run has ended (the lock is free and no check it started still runs), or when
            the timeout passes (F-31).
- complexity the rewrite of the functions over the limits, proposed as one epic, a feature per area and a PBI per
            function (crissp/testsuite/lib/rewrite.py); written through epic, feature and item only with write: true.
- dashboard builds the Tests dashboard's data and serves it with the UX suite (crissp/test.sh --dashboard, one local
            server); answers the address of the view asked for (tests or ux).
The writers are for the main session: agents never edit the backlog (crissp/AGENTS.md). The backlog's files are read
and written by backlog_files.py beside this file; the tool answers with its names (crissp.items, crissp.item).

    python3 crissp/tool/server.py            (Claude Code starts it; it speaks MCP on stdin/stdout)

It works for the project CRISSP_ROOT names, or the current directory (Claude Code starts it in the project's root).
"""

import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
import types
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("CRISSP_ROOT") or os.getcwd()).resolve()  # the project; never this file's place
# the framework this tool belongs to: its guards, when a project has none
ENGINE = Path(__file__).resolve().parent.parent
PROTOCOL = "2025-06-18"
# F-170: the crissp this server is, fixed when the session starts it (the crissp command passes it); the checkout's
# VERSION in the framework's own repository
RUNNING = os.environ.get("CRISSP_VERSION")
# what run may start: name → (script in crissp/, its arguments, in the background). A deploy is not here, on purpose.
RUNS = {
    "check-plan": ("check.sh", ["--plan"], False),
    "deploy-plan": ("deploy.sh", ["--plan"], False),
    "ux-status": ("ux.sh", ["--status"], False),
    "check": ("check.sh", [], True),
    "check-all": ("check-all.sh", [], True),
}
VIEWS = {"tests": "--dashboard", "ux": "--ux"}  # dashboard: which page of the one local server to answer
PLAN_TIMEOUT = 45  # seconds a plan may take: under a tool call budget of a minute (Vibe's, F-108)
DASHBOARD_WAIT = 45  # seconds to wait for the dashboard to say where it is (F-108: under a minute)
EXIT = re.compile(r"^\[crissp\] exit (\d+)$", re.MULTILINE)
WAIT = 45  # status with wait: seconds it waits by default (F-31; F-108: under a minute, then ask again) …
WAIT_MAX = 3600  # … and at most
WAIT_POLL = 0.5  # how often it looks while it waits


def module_at(path: Path, name: str) -> types.ModuleType | None:
    """The module in this file, loaded by its path (the tool runs as a script, with -I); None when it is not there."""
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location(f"crissp_{name}_for_the_tool", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def engine_module(name: str) -> types.ModuleType | None:
    """A module of the engine's testsuite/lib (F-170: pin); None in an engine without it (a test's empty engine)."""
    return module_at(ENGINE / "testsuite" / "lib" / f"{name}.py", name)


# the backlog's readers and writers, beside this file (crissp/tool/backlog_files.py)
backlog_files = module_at(Path(__file__).resolve().parent / "backlog_files.py", "backlog_files")
read, write = backlog_files.read, backlog_files.write  # a file's text ("" when missing); a write, all or nothing
backlog_amend = engine_module("backlog_amend")  # E11-F11-07: amend proposes; crissp approve amendment applies


def __getattr__(name: str):
    """The backlog's readers and writers answer as the tool's own (crissp.items, crissp.item): the UX suite, the board
    and the stages load this file for them."""
    try:
        return getattr(backlog_files, name)
    except AttributeError:
        raise AttributeError(f"the crissp tool has no {name}") from None


TOOLS = [
    {
        "name": "brief",
        "description": "Where the work on this repository stands: version, commit, release certificate, backlog items doing "
        "/ in review / next, open decisions, the number of open findings. Call it first in a session.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "stage",
        "description": "Where the work is in the six stages of the agentic SDLC (Discover, Plan, Build, Verify, Review, "
        "Release): what is in each and whose move it is. With a stage: what is in it and the instructions "
        "for helping the product owner with it. Call it at the start of a session, on a <!-- CRISSP --> "
        'prompt, and when asked for help with a stage ("crissp: help me with Plan").',
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "stage": {
                    "type": "string",
                    "enum": ["discover", "plan", "build", "verify", "review", "release"],
                    "description": "one stage: what is in it and how to help with it",
                }
            },
        },
    },
    *backlog_files.TOOLS,  # backlog, finding, decision, epic, feature, item: beside what answers them
    *(backlog_amend.TOOLS if backlog_amend else []),  # amend, right after item
    {
        "name": "complexity",
        "description": "The rewrite of the functions over crissp's limits of readable code, proposed as backlog work: "
        "one epic Readable code, a feature per area (a screen, a backend service, a folder), a PBI per function at 50 "
        "or more (else 30, else 16) with its target shape, the tests that pin it first, its score before and after, "
        "and what must stay green; what users feel first. Shows the proposal only; with write: true (after the "
        "product owner's yes) it writes what the backlog does not name yet." + backlog_files.MAIN,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"write": {"type": "boolean", "description": "true only after the product owner's yes"}},
        },
    },
    {
        "name": "run",
        "description": "Start a check of this repository: check (tests what changed since the last green state) or "
        "check-all (the full run: only with asked: true, when the product owner asked for it) in the background, then "
        "wait for its result with status (wait: true; never wait on the pid); or get an answer at once: "
        "check-plan (what check would run and how long), "
        "deploy-plan (what a deploy would rebuild and why), ux-status (what the UX team runs and what "
        "waits). It never deploys and never starts a UX round: those stay with the product owner. Commit "
        "first: the checks test what is committed.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["what"],
            "properties": {
                "what": {"type": "string", "enum": list(RUNS)},
                "asked": {
                    "type": "boolean",
                    "description": "check-all only: true when the product owner asked for the full run "
                    "in so many words (F-112); a wish to use crissp fully is no such ask",
                },
            },
        },
    },
    {
        "name": "status",
        "description": "How the checks started with run are doing: running or finished, the exit code, the last lines of "
        "their log, and whether a run holds the lock. With wait: true it answers once the run has ended "
        "(the lock is free and no check started with run still runs), or when timeout seconds have passed; "
        "that is the way to wait for a check, not its pid.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "wait": {
                    "type": "boolean",
                    "description": "wait until the run has ended (default false: answer at once)",
                },
                "timeout": {
                    "type": "number",
                    "description": f"with wait: seconds to wait at most (default {WAIT}, at most {WAIT_MAX})",
                },
            },
        },
    },
    {
        "name": "dashboard",
        "description": "Build the Tests dashboard's data from the last runs and serve it with the UX suite on 127.0.0.1 "
        "(crissp/test.sh --dashboard: one local server); answers the address of the view asked for: tests "
        "(what the runs proved, the backlog board with the open decisions and findings; the default) or ux "
        "(rounds, advice, designs, verdicts). The open page keeps itself current: a changed backlog, change "
        "or run result rebuilds its data. Never runs a test.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"view": {"type": "string", "enum": list(VIEWS), "description": "tests (default) or ux"}},
        },
    },
    {
        "name": "images",
        "description": "The base images this project may use (F-172): for every image its Dockerfiles, compose file and "
        "chart values name (or the one asked), whether it keeps the project's image policy (allowed registries in "
        "order, Docker Hardened Images on dhi.io first; pinned by digest), and the pinned image to use instead, "
        "falling back loudly to the official image when dhi.io does not answer. Call it before writing a FROM or an "
        "image: line; never a floating tag or latest.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {"image": {"type": "string", "description": "one image to ask about, like python:3.15-slim"}},
        },
    },
]


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)
    return done.stdout.strip() if done.returncode == 0 else ""


def brief(root: Path) -> str:
    version = read(root / "VERSION").strip() or "no VERSION"
    commit = git(root, "rev-parse", "--short", "HEAD") or "no commits yet"
    cert = read(root / "crissp" / "testsuite" / "results" / "release.json")
    try:
        c = json.loads(cert) if cert else None
    except json.JSONDecodeError:
        c = None
    certificate = f"green full run on {str(c.get('commit', ''))[:8]}" if c else "none"
    all_items = backlog_files.items(root)
    by = {s: [i for i in all_items if i["status"] == s] for s in backlog_files.STATUSES}
    line = lambda xs: ", ".join(f"{i['id']} {i['title']}" for i in xs) or "none"  # noqa: E731
    return "\n".join(
        [
            f"{root.name} {version} · commit {commit} · release certificate: {certificate}",
            f"Doing: {line(by['doing'])}",
            f"In review (waiting for the product owner): {line(by['review'])}",
            f"Next (first todo): {line(by['todo'][:3])}",
            "Open decisions: "
            + ("; ".join(f"{r['id']} {r['cells'][0][:90]}" for r in backlog_files.open_decisions(root)) or "none"),
            f"Open findings: {len(backlog_files.open_findings(root))} (the backlog tool with open=findings lists them)",
            "Ask the backlog tool for any F-/D-/E- id instead of reading the backlog files.",
            *[f"Rule: {line}" for line in rules(root)],
        ]
    )


def stage(root: Path, args: dict) -> str:
    """F-130: the six stages, from lib/stages.py: the project's own (a repository that carries the framework), else the
    engine's (an installed crissp)."""
    stages = module_at(script(root, "testsuite/lib/stages.py"), "stages")
    return stages.text(stages.state(root, backlog_files), args.get("stage"))  # one parser: the tool's own


def results(root: Path) -> Path:
    return root / "crissp" / "testsuite" / "results"


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


def script(root: Path, name: str) -> Path:
    """The project's own crissp/<name> (a repository that carries the framework), else the engine's (an installed
    crissp: the project holds only its data)."""
    for path in (root / "crissp" / name, ENGINE / name):
        if path.is_file():
            return path
    raise LookupError(f"crissp/{name} is missing")


def background(root: Path, key: str, argv: list[str]) -> int:
    """Start argv detached from this server (it outlives the session), its output and its exit code in the log."""
    out = results(root) / "mcp"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / f"{key}.log", "w") as log:
        proc = subprocess.Popen(
            ["/bin/sh", "-c", '"$0" "$@"; echo "[crissp] exit $?"', *argv],
            cwd=root,
            stdout=log,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            start_new_session=True,
        )
    # reaped the moment it ends (F-31): an unreaped child stays a zombie, which `kill -0 <pid>` still finds alive
    threading.Thread(target=proc.wait, name=f"reap-{key}", daemon=True).start()
    runs = json.loads(read(out / "runs.json") or "{}")
    runs[key] = {
        "pid": proc.pid,
        "started": datetime.datetime.now().strftime("%H:%M:%S"),
        "log": f"crissp/testsuite/results/mcp/{key}.log",
    }
    write(out / "runs.json", json.dumps(runs, indent=2) + "\n")
    return proc.pid


def held(root: Path) -> str:
    """Who holds the run lock (one run at a time), or nothing."""
    lock = results(root) / ".run.lock"
    pid = read(lock / "pid").strip()
    if pid.isdigit() and alive(int(pid)):
        return f"{read(lock / 'what').strip() or 'a run'} (pid {pid}, since {read(lock / 'since').strip() or '?'})"
    return ""


def run(root: Path, args: dict) -> str:
    what = args.get("what") or ""
    if what not in RUNS:
        raise ValueError(f"what must be one of {', '.join(RUNS)} (a deploy stays in the product owner's terminal)")
    if what == "check-all" and args.get("asked") is not True:  # F-112: the full run is the product owner's
        raise ValueError(
            "check-all (the full run) is the product owner's to start: ask them; once they asked for the "
            "full run, call run with what: check-all and asked: true. For your own work: what: check"
        )
    name, argv, detached = RUNS[what]
    path = script(root, name)
    if not detached:
        try:
            done = subprocess.run(
                [str(path), *argv],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=PLAN_TIMEOUT,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ValueError(
                f"{what} took longer than {PLAN_TIMEOUT}s; run crissp/{name} {' '.join(argv)} in a terminal"
            ) from None
        return f"crissp/{name} {' '.join(argv)} (exit {done.returncode})\n" + (done.stdout + done.stderr).strip()
    busy = held(root)
    if busy:
        raise ValueError(f"a run is in progress: {busy}. One run at a time; status follows it.")
    pid = background(root, what, [str(path), *argv])
    return (
        f"{what} started: crissp/{name} (pid {pid}, only to stop it). Wait for its result with status (wait: true), "
        f"not on the pid; log: crissp/testsuite/results/mcp/{what}.log"
    )


def started(root: Path) -> dict:
    return json.loads(read(results(root) / "mcp" / "runs.json") or "{}")


def running(root: Path) -> bool:
    """A run is on: the lock is held, or a check started with run has not said its exit code yet and still lives. The
    dashboard is no run: it is served until it is stopped."""
    return bool(held(root)) or any(
        key != "dashboard" and not EXIT.search(read(root / r["log"])) and alive(r["pid"])
        for key, r in started(root).items()
    )


def _wait_args(args: dict) -> tuple[bool, float]:
    """status's arguments: whether to wait, and for how long at most."""
    wait, timeout = args.get("wait", False), args.get("timeout", WAIT)
    if not isinstance(wait, bool):
        raise ValueError("wait is true or false")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout < 0:
        raise ValueError(f"timeout is a number of seconds (default {WAIT}, at most {WAIT_MAX})")
    return wait, min(timeout, WAIT_MAX)


def _waited(root: Path, timeout: float) -> bool:
    """Wait until no run is going any more, at most timeout seconds; False when one still is."""
    deadline = time.monotonic() + timeout
    while running(root):
        if time.monotonic() >= deadline:
            return False
        time.sleep(WAIT_POLL)
    return True


def _run_state(log: str, pid: int) -> str:
    """How a started run stands: finished with its exit code, running, or stopped without one."""
    ended = EXIT.findall(log)
    if ended:
        return f"finished, exit {ended[-1]}" + (" (green)" if ended[-1] == "0" else "")
    return "running" if alive(pid) else "stopped without an exit code"


def _run_lines(root: Path, key: str, r: dict) -> list[str]:
    """One started run: its heading and the last lines it wrote."""
    log = read(root / r["log"])
    tail = EXIT.sub("", log).rstrip().splitlines()[-12:]
    return ["", f"{key} · started {r['started']} · {_run_state(log, r['pid'])} · {r['log']}", *("  " + t for t in tail)]


def status(root: Path, args: dict | None = None) -> str:
    wait, timeout = _wait_args(args or {})
    if wait and not _waited(root, timeout):
        return f"Still running after {timeout:g}s; ask status (wait: true) again.\n" + status(root)
    runs = started(root)
    lock = f"Lock: {held(root) or 'free'}"
    if not runs:
        return lock + "\nNothing started with run yet."
    return "\n".join([lock, *(line for key, r in runs.items() for line in _run_lines(root, key, r))])


def served(url: str, root: Path | None = None) -> bool:
    """The address answers with the dashboard itself, not with an error page or another program; given a project, its
    stamp names that project too (F-09: never another project's dashboard). Only this machine's address is opened
    (F-91): the address is read from a log the project's own script writes."""
    where = urllib.parse.urlsplit(url)
    if where.scheme != "http" or where.hostname != "127.0.0.1":
        return False
    try:
        with urllib.request.urlopen(url, timeout=2) as answer:  # noqa: S310 - http://127.0.0.1 only, see above
            if 'id="sessions"' not in answer.read(65536).decode(errors="replace"):
                return False
        if root is None:
            return True
        with urllib.request.urlopen(url.rstrip("/") + "/stamp", timeout=2) as answer:  # noqa: S310 - the same address
            return json.loads(answer.read(65536)).get("root") == str(Path(root).resolve())
    except (OSError, ValueError):
        return False


def dashboard(root: Path, args: dict | None = None) -> str:
    view = (args or {}).get("view") or "tests"
    if view not in VIEWS:
        raise ValueError(f"view must be one of {', '.join(VIEWS)}")
    path = script(root, "test.sh")
    log = results(root) / "mcp" / "dashboard.log"
    running = re.search(r"Dashboard: (http://127\.0\.0\.1:\d+)/", read(log))
    if running and served(running.group(1) + "/dashboard/", root):  # F-108: never a second test.sh over a running one
        page = "ux" if view == "ux" else "dashboard"
        return f"Dashboard: {running.group(1)}/{page}/ (served already; the open page keeps itself current)"
    background(root, "dashboard", [str(path), VIEWS[view]])
    deadline = time.monotonic() + DASHBOARD_WAIT
    while time.monotonic() < deadline:
        text = read(log)
        found = re.search(r"Dashboard: (\S+)", text)
        # what the script says is checked: it says so before the server is up (the Tests page answers for both views)
        if found and served(re.sub(r"/ux/$", "/dashboard/", found.group(1)), root):
            return f"Dashboard: {found.group(1)} (data rebuilt from the last runs; the open page keeps itself current)"
        if EXIT.search(text):
            raise ValueError("the dashboard did not start:\n" + EXIT.sub("", text).strip()[-1500:])
        time.sleep(0.2)
    raise ValueError(
        f"the dashboard said nothing in {DASHBOARD_WAIT}s; it may still be starting: call dashboard again "
        "(see crissp/testsuite/results/mcp/dashboard.log)"
    )


pin = engine_module("pin")
standards_lib = engine_module("standards")  # E12-F1-02: the engineering standard's rules, per item
TOOLS += [standards_lib.TOOL] if standards_lib else []
guard_policy = engine_module("guard_policy")  # F-172, F-173: the rules every agent gets, and the images tool
rewrite = engine_module("rewrite")  # E11-F6-01: the complexity tool


def complexity(root: Path, args: dict) -> str:
    """E11-F6-01: the rewrite of the functions over the limits, proposed as backlog work; written only with write."""
    if rewrite is None:
        raise LookupError("this crissp has no complexity proposal (lib/rewrite.py)")
    return rewrite.tool(root, args, backlog_files)


def version() -> str:
    """The crissp this server is: CRISSP_VERSION, else the framework checkout's VERSION."""
    return RUNNING or read(ENGINE.parent / "VERSION").strip() or "unknown"


def rules(root: Path) -> list[str]:
    """F-171 to F-175: the project's rules, said with every brief (instructions alone do not hold an agent: the git
    hook, the agents' guard and the full run refuse what they say)."""
    return guard_policy.rules(root) if guard_policy else []


def images(root: Path, args: dict, reachable=None) -> str:
    """F-172: every image the project names (or the one asked), whether it keeps the image policy, and the one to use
    instead: Docker Hardened Images (dhi.io) when that registry answers here, else the official image, by digest."""
    if guard_policy is None:
        raise LookupError("this crissp has no image policy (lib/guard_policy.py)")
    conf = guard_policy.load(root).get("audit") or {}
    policy = guard_policy.policy(conf)
    asked = str(args.get("image") or "").strip()
    names = [asked] if asked else guard_policy.found(root, conf)[0]
    dhi = (reachable or guard_policy.reachable)() if guard_policy.DHI in policy["registries"] else None
    lines = [
        f"Registries, in order: {', '.join(policy['registries'])}; every image pinned by digest."
        + (
            ""
            if dhi is None
            else " dhi.io answers here."
            if dhi
            else " !! dhi.io does not answer here: the official images instead, until it does (docker login dhi.io)."
        )
    ]
    if not names:
        lines.append("No images named yet (Dockerfiles, docker-compose.yml, the chart's values).")
    for image in names:
        why = guard_policy.image_problems(root, {"image_policy": policy}, [image], set(), dhi=dhi)
        lines.append(why[0] if why else f"image {image}: keeps the policy")
    return "\n".join(lines)


def checked_item(root: Path, args: dict) -> str:
    """The item tool: a new PBI's Standards line names only what the engineering standard has (E12-F1-02)."""
    if args.get("feature") and standards_lib and args.get("standards"):
        standards_lib.check_refs(root, str(args["standards"]))
    return backlog_files.item(root, args)


def standards(root: Path, args: dict) -> str:
    if standards_lib is None:
        raise LookupError("crissp/testsuite/lib/standards.py is missing")
    return standards_lib.answer(root, args)


HANDLERS = {
    "stage": lambda root, args: stage(root, args),
    "backlog": lambda root, args: backlog_files.backlog(root, args),
    "finding": lambda root, args: backlog_files.finding(root, args),
    "decision": lambda root, args: backlog_files.decision(root, args),
    "epic": lambda root, args: backlog_files.epic(root, args),
    "feature": lambda root, args: backlog_files.feature(root, args),
    "item": lambda root, args: checked_item(root, args),
    "run": lambda root, args: run(root, args),
    "status": lambda root, args: status(root, args),
    "dashboard": lambda root, args: dashboard(root, args),
    "images": lambda root, args: images(root, args),
    "complexity": lambda root, args: complexity(root, args),
    "standards": lambda root, args: standards(root, args),
}  # by name at call time, so a test's stand-in for one is the one called
# E11-F11-07: amend, and item held from review while an amendment waits for the product owner
HANDLERS |= backlog_amend.handlers(HANDLERS["item"]) if backlog_amend else {}


# F-227: crissp.item is the item tool's own handler, so what loads this file (the UX suite's accept) is held from review
# while an amendment waits; HANDLERS["item"] is looked up at each call, so a stand-in or a later chain is the one called
def item(root: Path, args: dict) -> str:
    return HANDLERS["item"](root, args)


refactor_tools = engine_module("refactor_tools")  # E11-F10: the refactor tools, one module each (lib/refactor_*.py)
refactor = refactor_tools.loaded() if refactor_tools else {}
TOOLS += refactor_tools.tools(refactor) if refactor else []
HANDLERS |= refactor_tools.handlers(refactor) if refactor else {}


def call(root: Path, name: str, args: dict) -> dict:
    """A tool's answer as MCP content; a wrong question is an answer that says so (isError), never a crash. F-170: when
    the project's pin moved after this server started (an upgrade), every answer says to restart it, and nothing runs
    with the older crissp."""
    moved = pin.restart(RUNNING, root) if pin else None
    if moved:
        return {"content": [{"type": "text", "text": moved}], "isError": True}
    try:
        if name == "brief":
            text = brief(root)
        elif name in HANDLERS:
            text = HANDLERS[name](root, args)
        else:
            raise ValueError(f"unknown tool {name}")
    except (LookupError, ValueError) as err:
        return {"content": [{"type": "text", "text": str(err)}], "isError": True}
    return {"content": [{"type": "text", "text": text}]}


def handle(root: Path, msg: dict) -> dict | None:
    """One JSON-RPC message in, its answer out (None for a notification)."""
    method, mid = msg.get("method"), msg.get("id")
    if mid is None:
        return None
    if method == "initialize":
        result = {
            "protocolVersion": (msg.get("params") or {}).get("protocolVersion", PROTOCOL),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "crissp", "version": version()},
            "instructions": "The way of working of this repository. Call brief and stage at the start, and call stage "
            "on a <!-- CRISSP --> prompt: say which stage the work is in and offer to help "
            'with it ("crissp: help me with <stage>" asks for it; call stage with that stage '
            "and do what it says). Ask backlog for "
            "F-/D-/E- ids instead of reading crissp/backlog files; write findings, decisions, "
            "epics, features and PBIs with finding, decision, epic, feature and item instead of "
            "editing them; start the checks with run, wait for them with status (wait: true), "
            "show the dashboard with dashboard. Deploying stays in the product owner's terminal. brief "
            "ends with the project's rules (one Python version, digest-pinned images from the images tool, the limits "
            "of readable code, crissp's own files and the backlog never edited by hand, no deleting of volumes or "
            "images without the product owner): the git hook, the agents' guard and the full run refuse what breaks them.",
        }
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        params = msg.get("params") or {}
        result = call(root, params.get("name", ""), params.get("arguments") or {})
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(root: Path, stdin=sys.stdin, stdout=sys.stdout) -> int:
    """Read one JSON message per line, answer each request on its own line, until stdin closes."""
    for line in stdin:
        if not line.strip():
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            answer = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "not JSON"}}
        else:
            answer = handle(root, msg)
        if answer is not None:
            stdout.write(json.dumps(answer) + "\n")
            stdout.flush()
    return 0


if __name__ == "__main__":
    sys.exit(serve(ROOT))
