"""The crissp command: one door to the framework for the project in the current directory.

    crissp init [--product NAME] [--owner NAME] [--python 3.X] [--yes] [--no-git] [--no-deploy]
                [--baseline FILE [--trust VIA=KEY]]
                              bring this folder in: git init when it is no repository yet, then the agreement, the
                              backlog, the configuration and the deploy template; never overwrites, never commits.
                              --baseline: before the first commit, the gate files a platform's scaffold wrote become
                              the project's starting gates when that platform signed exactly them (F-203; its key from
                              crissp/testsuite/approvers.json, or --trust, which init writes there).
                              Also writes .vibe/config.toml (the crissp MCP server for Mistral Vibe, pinned like
                              .mcp.json, naming this folder; not in git, F-100) and, when Vibe is installed (VIBE_HOME or
                              ~/.vibe), asks to add this folder to its trusted_folders.toml (--yes: adds it; F-24,
                              F-28). Writes
                              .githooks/pre-commit and sets core.hooksPath, unless the repository has hooks of its
                              own (F-50). A suites.json it keeps gets the steps a newer crissp brings (quality,
                              licenses, dast; F-145)
    crissp check [--plan]     test what changed since the last green state (crissp/check.sh)
    crissp check-all          the full run (crissp/check-all.sh)
    crissp deploy [...]       behind the release gate (crissp/deploy.sh: --plan, --cluster, --cluster-plan)
    crissp dashboard          the Tests dashboard and the UX suite on one local server (crissp/test.sh --dashboard)
    crissp secure             register your passkey for this project on the dashboard's Secure page, on localhost
                              (crissp/test.sh --secure; E12-F2-07): its public key goes into approvers.json
    crissp ux [...]           the UX suite (crissp/ux.sh: --list, --status, --shoot, --map, --discover, --round, --propose)
    crissp repair [--yes]     say what this project has out of place (old steps on src/, a UX suite walking a dev
                              server, files in crissp/uxsuite/); --yes puts it in place, never deleting or committing
    crissp hook               the lint steps, as git runs them before every commit (.githooks/pre-commit; F-50)
    crissp mcp                the crissp MCP server on stdin/stdout (.mcp.json starts it)
    crissp approve <file>... --why "..." | crissp approve test <item> [<criterion>]
                              approve a gate's change (a lint, test or scan setting, a baseline, a suppression; F-176)
                              or an item's tests (tests/api|ui/<item>*.json, shown with their hash; E12-F2-06), once
                              the product owner chose Approve in the agent's own question (F-187) or at a terminal;
                              --by "Name <email>" --via <platform> --answer <signed answer>: given on a platform that
                              signed the product owner's yes with the key crissp/testsuite/approvers.json trusts (F-203)
    crissp tripwire --seen [--why "..."]
                              close the tripwire hits the product owner has seen, with the same yes as crissp
                              approve (E6-F7-02): crissp check no longer lists them, a new session's are open again
    crissp guard              the pre-tool hook of Vibe (.vibe/hooks.toml) and Claude Code (.claude/settings.json):
                              refuses a write into what crissp owns, its engine run by hand, and deleting data
    crissp practices --claude|--vibe <event>
                              the agents' practices hooks: the building practices when work starts (E11-F4-03)
    crissp version            which crissp runs and from where, the project's pin (.mcp.json), the newest on PyPI and
                              every other crissp on PATH (F-170)
    crissp --version          the crissp that runs: `crissp <version>`

Every command says loudly, on stderr, when the crissp that runs is not the one the project pins, or (in a terminal)
older than the newest on PyPI (F-170). The one upgrade: `uvx crissp@latest repair --yes`.

The engine (the guards, the tool, the suites, the look and the templates) is part of this package; a project keeps only
its own data. The project is --root, CRISSP_ROOT, or the nearest folder upwards with crissp/testsuite/suites.json
(else the current directory)."""

import argparse
import datetime
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from crissp import __version__

HERE = Path(__file__).resolve().parent
# Installed: the engine is package data next to this file. In this repository's checkout: its crissp/ folder.
ENGINE = HERE / "engine" if (HERE / "engine").is_dir() else HERE.parents[1] / "crissp"
TEMPLATE = ENGINE / "template"
DEPLOY_TEMPLATE = ("helm", "terraform", "deploy.json", ".env.production.example", "README.md")
SCRIPTS = {"check": "check.sh", "check-all": "check-all.sh", "deploy": "deploy.sh", "ux": "ux.sh"}
# F-176, E11-F4-03, E6-F7-02: arguments pass on untouched
PASSED = {"approve": "gatekeep.py", "practices": "practices.py", "tripwire": "tripwire_seen.py"}
SKIP = {"__pycache__", ".DS_Store", "results"}


def engine_module(name: str):
    """A module of the engine's testsuite/lib, shared with the engine's scripts (F-26: vibe, also used by repair)."""
    spec = importlib.util.spec_from_file_location(f"crissp_engine_{name}", ENGINE / "testsuite" / "lib" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vibe = engine_module("vibe")
hook = engine_module("hook")  # F-50: the lint before every commit, also used by repair
lint_start = engine_module("lint_start")  # F-155: the lint baseline of every frontend_lint step, also used by init
upgrade = engine_module("upgrade")  # F-145: the steps a newer crissp brings, also used by repair
pin = engine_module("pin")  # F-170: the one pin (.mcp.json) and what to say when the running crissp is another
guards = engine_module("guards")  # F-171 to F-175: what an agent may not change on its own, and the agents' guard
practices = engine_module("practices")  # E11-F4-03: the practices hooks next to the guard
gatekeep = engine_module("gatekeep")  # F-176: what crissp init writes into the gates is crissp's own


def find_root(start: Path, env: dict) -> Path:
    """The project: CRISSP_ROOT, else the nearest folder upwards that holds crissp/testsuite/suites.json, else start."""
    if env.get("CRISSP_ROOT"):
        return Path(env["CRISSP_ROOT"]).resolve()
    for folder in (start, *start.parents):
        if (folder / "crissp" / "testsuite" / "suites.json").is_file():
            return folder
    return start


def fill(text: str, values: dict) -> str:
    for key, value in values.items():
        text = text.replace("{{" + key + "}}", value)
    return text


def plan_init(root: Path, values: dict, deploy: bool) -> list[tuple[Path, Path, bool]]:
    """What init would write: (source, target, fill placeholders), for every target that does not exist yet."""
    files: list[tuple[Path, Path, bool]] = []

    def tree(src: Path, dst: Path, placeholders: bool = True) -> None:
        for path in sorted(src.rglob("*")):
            if path.is_file() and not SKIP & set(path.relative_to(src).parts):
                files.append((path, dst / path.relative_to(src), placeholders))

    for name in ("CLAUDE.md", "AGENTS.md", "CHANGELOG.md", "VERSION"):
        files.append((TEMPLATE / name, root / name, True))
    files.append((TEMPLATE / "mcp.json", root / ".mcp.json", True))
    files.append((TEMPLATE / "vibe" / "config.toml", root / ".vibe" / "config.toml", True))  # F-24/F-100: Vibe's MCP
    files.append((TEMPLATE / "githooks" / "pre-commit", root / ".githooks" / "pre-commit", False))  # F-50: the lint
    files.append(
        (
            TEMPLATE / "agents" / "skills" / "crissp" / "SKILL.md",
            root / ".agents" / "skills" / "crissp" / "SKILL.md",
            False,
        )
    )  # F-111: the crissp skill, for an agent that reads .agents/skills (Vibe)
    tree(TEMPLATE / "crissp", root / "crissp")
    files.append((ENGINE / "CRISSP.md", root / "crissp" / "CRISSP.md", False))
    tree(ENGINE / "standards", root / "crissp" / "standards", placeholders=False)  # E12-F1-05: the standard (D-08)
    if deploy:
        for name in DEPLOY_TEMPLATE:
            src = ENGINE / "deploy" / name
            if src.is_dir():
                tree(src, root / "crissp" / "deploy" / name, placeholders=False)
            else:
                files.append((src, root / "crissp" / "deploy" / name, False))
    return files


def merge_ignore(target: Path, rules: str) -> bool:
    """Add the framework's ignore rules a .gitignore lacks (never replacing what is there); True when it changed."""
    have = target.read_text().splitlines() if target.is_file() else []
    missing = [line for line in rules.splitlines() if line and line not in have]
    if not missing:
        return False
    text = "\n".join(have)
    text = (text + "\n\n" if text.strip() else "") + "\n".join(missing) + "\n"
    target.write_text(text)
    return True


def windows() -> bool:
    return os.name == "nt"


def system() -> str:
    """F-25: the system's name, for the messages: Windows, macOS or Linux."""
    if windows():
        return "Windows"
    return "macOS" if sys.platform == "darwin" else "Linux"


def vibe_note(root: Path, env: dict, confirm=lambda question: True) -> str:
    """F-25: one line for init: the system, whether vibe is installed, and what the onboarding did. F-28: trusting is
    the decision Vibe's own prompt is for, so it is asked (confirm) before the folder is added."""
    home = vibe.home(env)
    if home.is_dir():
        question = f"Trust {root} in Vibe ({home / vibe.FILE}), so Vibe loads .vibe/config.toml? [Y/n] "
        if vibe.state(home, root) == "absent" and not confirm(question):
            return (
                f"Vibe on {system()}: {root} not trusted, as you chose; 'crissp repair --yes' or vibe itself "
                "trusts it later."
            )
        return f"Vibe on {system()}: {vibe.trust(home, root)}"
    on = shutil.which("vibe")
    if on:
        return (
            f"Vibe on {system()}: vibe is at {on}, but {home} does not exist yet; start vibe once, then "
            "'crissp repair' trusts this folder. .vibe/config.toml is written either way."
        )
    return (
        f"Vibe on {system()}: not installed; .vibe/config.toml is written, and 'crissp repair' trusts this "
        "folder once Vibe is installed."
    )


def hook_note(root: Path) -> str:
    """F-50: core.hooksPath .githooks, so git runs the lint steps before every commit; never over hooks of its own."""
    now = hook.state(root)
    if now == "off":
        hook.turn_on(root)
        now = "on"
    if now == "on":
        return "git hook: on (core.hooksPath .githooks): git runs the lint steps before every commit."
    if now == "no-git":
        return "git hook: no git repository: after git init, crissp repair --yes turns .githooks/pre-commit on."
    return f"git hook: not turned on: {hook.needs(root)}."


def starting_gates(root: Path, args, before: dict[str, bytes], out) -> int:
    """F-203, crissp init --baseline: the scaffold's gate files, signed by a platform the project trusts for the
    person who made the project, become the project's starting gates (0), or nothing is recorded (2)."""
    try:
        token = Path(args.baseline).read_text()
    except OSError as e:
        print(f"--baseline: {e}", file=out)
        return 2
    return gatekeep.baseline(root, token, before, args.trust, out=out)


def git_and_gates(root: Path, args, before: dict[str, bytes], out) -> int:
    """git init when the folder is no repository yet (unless --no-git), then the starting gates (--baseline)."""
    if not args.no_git and not (root / ".git").exists():
        if not shutil.which("git"):
            print("git is not installed: install it, or pass --no-git.", file=out)
            return 2
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        print(f"git init: {root}", file=out)
    return starting_gates(root, args, before, out) if args.baseline else 0


def trust(text: str) -> tuple[str, str]:
    """--trust <via>=<key>: the platform's name and its public key (raw Ed25519, standard base64)."""
    via, eq, key = text.partition("=")
    if not (eq and via.strip() and key.strip()):
        raise argparse.ArgumentTypeError("give it as <platform>=<public key>, like DevOS=AbC...=")
    return via.strip(), key.strip()


def init(root: Path, args, env: dict, out=None, ask=input) -> int:
    out = sys.stdout if out is None else out
    values = {
        "PRODUCT": args.product or root.name,
        "OWNER": args.owner or "the product owner",
        "REPOSITORY": root.name,
        "DATE": datetime.date.today().isoformat(),
        "VERSION": "0.1.0",
        "CRISSP_VERSION": __version__,
        "PYTHON": args.python or guards.PYTHON,  # F-173: the project's one Python, the newest unless --python says
    }
    values |= vibe.fields(root, *vibe.server(root, __version__))  # F-100: .vibe/config.toml names this folder
    if not args.yes and ask(
        f"Bring {root} in as {values['PRODUCT']} (C.R.I.S.S.P. {__version__})? [y/N] "
    ).strip().lower() not in ("y", "yes"):
        print("Nothing changed.", file=out)
        return 1
    before = gatekeep.gate_files(root)
    if git_and_gates(root, args, before, out):
        return 2
    made, kept = make_files(root, values, deploy=not args.no_deploy)
    if merge_ignore(root / ".gitignore", (TEMPLATE / "gitignore.crissp").read_text()):
        made.append(".gitignore (rules added)")
    made += add_new_steps(root)
    made += lint_baseline(root, env)
    made += guard_files(root)
    if gatekeep.vouch(root, before, f"crissp init {__version__}"):  # its own gate files need no approval of yours
        made.append(f"{gatekeep.APPROVALS} (crissp's own gate files)")
    confirm = (lambda q: True) if args.yes else (lambda q: ask(q).strip().lower() in ("", "y", "yes"))
    print(hook_note(root), file=out)
    print(vibe_note(root, env, confirm), file=out)  # F-24/F-25: Vibe loads project-local config only in trusted folders
    if windows():  # F-14: the guards are bash scripts; on native Windows they run inside WSL 2
        print(
            "Windows: crissp check, check-all, deploy, ux and dashboard are bash scripts — run them inside "
            "WSL 2; the Vibe onboarding above works natively.",
            file=out,
        )
    print(
        f"C.R.I.S.S.P. {__version__} for {values['PRODUCT']}: {len(made)} made, {len(kept)} kept as they were.",
        file=out,
    )
    for rel in made:
        print(f"  made  {rel}", file=out)
    for rel in kept:
        print(f"  kept  {rel}", file=out)
    print(
        "\nNext: fill in the <!-- CRISSP: … --> blocks (Claude does this with you, and first asks how many backends\n"
        "and frontends the product has: a large one is better split into parts of its own), name the product's parts\n"
        "in crissp/testsuite/suites.json, review the diff, and commit when you are happy. Nothing was committed.\n"
        "Every Claude or Vibe session then opens with the stage the work is in (Discover, Plan, Build, Verify,\n"
        "Review, Release) and offers help with it; `crissp dashboard` shows the same on its Stages page.",
        file=out,
    )
    return 0


def make_files(root: Path, values: dict, deploy: bool) -> tuple[list[str], list[str]]:
    """The template's files that are not there yet (made, filled in), and the ones that are (kept as they are)."""
    made, kept = [], []
    for src, dst, placeholders in plan_init(root, values, deploy=deploy):
        rel = dst.relative_to(root)
        if dst.exists():
            kept.append(str(rel))
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        if placeholders:
            dst.write_text(fill(src.read_text(), values))
        else:
            shutil.copyfile(src, dst)
        shutil.copymode(src, dst)
        made.append(str(rel))
    return made, kept


def guard_files(root: Path) -> list[str]:
    """F-175: the agents' own tools refuse what crissp owns: Vibe's pre_tool hook (.vibe/hooks.toml, not in git) and
    Claude Code's deny rules and PreToolUse hook (.claude/settings.json: added to, the project's own settings stay)."""
    line = guards.guard_command(*vibe.server(root, __version__))
    made = []
    hooks = root / ".vibe" / "hooks.toml"
    if not hooks.exists():
        hooks.parent.mkdir(parents=True, exist_ok=True)
        hooks.write_text(practices.vibe_hooks(line))
        made.append(".vibe/hooks.toml (crissp's guard for Vibe)")
    settings = root / ".claude" / "settings.json"
    try:
        have = json.loads(settings.read_text()) if settings.is_file() else {}
    except ValueError:
        return made  # not JSON: `crissp repair` says nothing is guessed
    if isinstance(have, dict) and practices.claude_settings(have, line) != have:
        settings.parent.mkdir(parents=True, exist_ok=True)
        settings.write_text(json.dumps(practices.claude_settings(have, line), indent=1) + "\n")
        made.append(".claude/settings.json (crissp's guard for Claude Code)")
    return made


def guard(root: Path, stdin=None, out=None) -> int:
    """F-175: the pre-tool hook of Vibe and Claude Code: a tool call in, deny (with why) or nothing out."""
    stdin = sys.stdin if stdin is None else stdin
    out = sys.stdout if out is None else out
    try:
        event = json.loads(stdin.read() or "{}")
    except ValueError:
        return 0  # not a tool call crissp can read: the agent's own rules decide
    if not isinstance(event, dict):
        return 0
    where = Path(str(event.get("cwd") or root))
    said, code = guards.answer(event, find_root(where, {}) if event.get("cwd") else root)
    if said:
        out.write(said + "\n")
    return code


def add_new_steps(root: Path) -> list[str]:
    """F-145: a suites.json init kept (the project's own) gets the steps a newer crissp brings; what it says it made."""
    suites = root / "crissp" / "testsuite" / "suites.json"
    try:
        data = json.loads(suites.read_text())
    except (OSError, ValueError):
        return []  # not there, or broken: `crissp repair` says it, nothing is guessed
    if not isinstance(data, dict) or not isinstance(data.get("steps", []), list):
        return []
    gap = upgrade.add(data, json.loads((TEMPLATE / "crissp" / "testsuite" / "suites.json").read_text()))
    if gap["steps"] or gap["audit"] or gap["rules"]:
        suites.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    return [f"crissp/testsuite/suites.json (steps added: {', '.join(gap['steps'])})"] if gap["steps"] else []


def lint_baseline(root: Path, env: dict) -> list[str]:
    """F-155: a project with a frontend or a backend already: its lint baseline, so the lint is green from the first
    run (E11-F1-02: the backend's knots over crissp's limits too)."""
    if not lint_start.pending(root):
        return []
    lint_start.start(root, engine_env(root, env))
    return [f"{lint_start.lint_ratchet.BASELINE} (what the lint finds now: it only goes down)"]


def engine_env(root: Path, env: dict) -> dict:
    """The environment the engine's scripts run in: the project, and this Python first on PATH (they call python3)."""
    return {
        **env,
        "CRISSP_ROOT": str(root),
        "CRISSP_COMMAND": "crissp",  # the guards then name `crissp …` (F-04)
        "CRISSP_VERSION": __version__,  # crissp repair moves the .mcp.json pin to this version (F-20)
        "PATH": os.pathsep.join([str(Path(sys.executable).parent), env.get("PATH", "")]),
        "CRISSP_PYTHON": sys.executable,  # F-186: the engine's helpers run on this Python, not on what uv or PATH finds
    }


def asks_pypi(env: dict, err) -> bool:
    """F-170: PyPI is asked only for a person at a terminal (at most once a day), never with CRISSP_OFFLINE."""
    return not env.get("CRISSP_OFFLINE") and bool(getattr(err, "isatty", lambda: False)())


def say_versions(root: Path, env: dict, err=None) -> None:
    """F-170: loudly, on stderr, when the crissp that runs is not the pinned one, or older than the newest."""
    err = sys.stderr if err is None else err
    newest = pin.latest(env) if asks_pypi(env, err) else None
    err.write(pin.loud(pin.warnings(__version__, root, newest)))
    err.flush()


def running_from() -> str:
    return f"{sys.executable}, {HERE}"


def run_script(root: Path, name: str, argv: list[str], env: dict) -> int:
    return subprocess.run(
        ["bash", str(ENGINE / name), *argv], cwd=root, env=engine_env(root, env), check=False
    ).returncode


PLAIN = (  # the commands without options of their own
    ("dashboard", "the Tests dashboard and the UX suite on 127.0.0.1"),
    ("secure", "register your passkey for this project (the dashboard's Secure page)"),
    ("hook", "the lint steps, as git runs them before every commit (.githooks/pre-commit)"),
    ("mcp", "the crissp MCP server on stdin/stdout"),
    ("guard", "the agents' pre-tool hook: refuses writes into what crissp owns (F-175)"),
    ("version", "which crissp runs, the project's pin, the newest on PyPI, other crissps on PATH"),
)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="crissp", description="C.R.I.S.S.P. for the project in this folder.")
    p.add_argument("--version", action="store_true", help="print the crissp that runs (crissp version: more)")
    p.add_argument("--root", help="the project (default: CRISSP_ROOT or the nearest crissp project upwards)")
    sub = p.add_subparsers(dest="command", required=True)
    i = sub.add_parser(
        "init", help="bring this folder in (git init, agreement, backlog, configuration, deploy template)"
    )
    i.add_argument("--product", help="the product's name (default: the folder's name)")
    i.add_argument("--owner", help="the product owner's name")
    i.add_argument("--yes", action="store_true", help="do not ask")
    i.add_argument("--no-git", action="store_true", help="do not run git init")
    i.add_argument("--no-deploy", action="store_true", help="leave out the Helm chart and Terraform")
    i.add_argument("--python", help="the product's Python version, like 3.15 (default: the newest stable one)")
    i.add_argument(
        "--baseline",
        metavar="FILE",
        help="a new project's starting gates: the token a trusted platform signed (its gate files, who made it)",
    )
    i.add_argument(
        "--trust",
        metavar="VIA=KEY",
        type=trust,
        help="the platform and its public key (raw Ed25519, base64) the baseline is checked with; kept in "
        "crissp/testsuite/approvers.json",
    )
    for name, help_ in (
        ("check", "test what changed (--plan)"),
        ("check-all", "the full run"),
        ("deploy", "deploy behind the release gate (--plan, --cluster, --cluster-plan)"),
        ("ux", "the UX suite (--list, --status, --shoot, --map, --discover, --round, --propose)"),
    ):
        sub.add_parser(name, help=help_, add_help=False)  # its options belong to the guard: passed on untouched
    for name, help_ in PLAIN:
        sub.add_parser(name, help=help_)
    lint = sub.add_parser("lint", help="the frontend lint's baseline: --baseline writes it again for every frontend")
    lint.add_argument("--baseline", action="store_true", required=True, help="write it from what the lint finds now")
    r = sub.add_parser("repair", help="what this project has out of place; --yes puts it in place")
    r.add_argument("--yes", action="store_true", help="put it in place (never deletes, never commits)")
    sub.add_parser(
        "approve", help="the product owner approves a change to a gate: <file>... --why (F-176)", add_help=False
    )
    sub.add_parser(
        "tripwire", help="the product owner closes the tripwire hits they have seen: --seen (E6-F7-02)", add_help=False
    )
    sub.add_parser("practices", help="the agents' practices hooks: --claude|--vibe <event> (E11-F4-03)", add_help=False)
    return p


def dashes(argv: list[str]) -> list[str]:
    """F-22: Teams, Outlook and Word turn -- into an em or en dash; a leading one is read as -- (only at the start)."""
    return ["--" + a[1:] if a[:1] in ("\u2014", "\u2013") and len(a) > 1 else a for a in argv]


def split(argv: list[str]) -> tuple[list[str], list[str]]:
    """crissp's own part of the command line (up to a guard's name) and the guard's part (after it, untouched)."""
    i = 0
    while i < len(argv):
        if argv[i] == "--root":
            i += 2
            continue
        if argv[i] in SCRIPTS or argv[i] in PASSED:
            return argv[: i + 1], argv[i + 1 :]
        i += 1
    return argv, []


def quiet(command: str, root: Path, passed: list[str], env: dict) -> int:
    """The commands that say no versions first: guard and practices (an agent's hooks: no stderr, no network),
    approve (F-176, F-187: the product owner's yes, its output the question to ask) and version (the version talk)."""
    if command == "guard":
        return guard(root)
    if command in PASSED:
        return subprocess.run(
            [sys.executable, str(ENGINE / "testsuite" / "lib" / PASSED[command]), *passed],
            cwd=root,
            env=engine_env(root, env),
            check=False,
        ).returncode
    newest = None if env.get("CRISSP_OFFLINE") else pin.latest(env)
    print(pin.report(__version__, running_from(), root, env, newest=newest))
    return 0


def main(argv: list[str] | None = None, env: dict | None = None) -> int:
    env = dict(os.environ if env is None else env)
    own, passed = split(dashes(sys.argv[1:] if argv is None else argv))
    if "--version" in own:  # F-170: the running crissp on stdout (the hook compares it), what is off on stderr
        print(f"crissp {__version__}")
        say_versions(find_root(Path(os.getcwd()).resolve(), env), env)
        return 0
    args = parser().parse_args(own)
    if args.command == "init":
        root = Path(args.root or os.getcwd()).resolve()
        say_versions(root, env)
        return init(root, args, env)
    root = Path(args.root).resolve() if args.root else find_root(Path(os.getcwd()).resolve(), env)
    if args.command in ("guard", "approve", "practices", "tripwire", "version"):
        return quiet(args.command, root, passed, env)
    say_versions(root, env)
    return dispatch(root, args, passed, env)


def engine_command(args: argparse.Namespace) -> list[str] | None:
    """What the engine's Python runs for this command (after the interpreter), or None when it is a script's."""
    lib = ENGINE / "testsuite" / "lib"
    return {
        "repair": [str(lib / "repair.py"), *(["--yes"] if getattr(args, "yes", False) else [])],
        "lint": [str(lib / "lint_start.py"), "--redo"],
        "hook": [str(lib / "hook.py")],
        "mcp": ["-I", str(ENGINE / "tool" / "server.py")],
    }.get(args.command)


def dispatch(root: Path, args: argparse.Namespace, passed: list[str], env: dict) -> int:
    """The commands that print the versions first: a dashboard page, the engine's Python, or a guard's script."""
    if args.command in ("dashboard", "secure"):
        return run_script(root, "test.sh", [f"--{args.command}"], env)
    command = engine_command(args)
    if command:
        return subprocess.run([sys.executable, *command], cwd=root, env=engine_env(root, env), check=False).returncode
    return run_script(root, SCRIPTS[args.command], passed, env)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
