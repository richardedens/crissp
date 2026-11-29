"""What an agent may not change on its own (F-171 to F-173): checked before every commit (lib/hook.py) and in the full
run (the audit step), so an instruction an agent skips still stops at a check.

    owned / drift / restore   F-171: the files crissp owns in a project (its framework text, its skill, its git hook,
                              the deploy chart's templates) are this crissp's, byte for byte. An edit is named and
                              refused; `crissp repair --yes` puts crissp's back. A product's own settings live in its
                              own files (crissp/deploy/deploy.json, the chart's values.yaml, suites.json), never there.
    image_problems / advice   F-172: every image a Dockerfile (FROM) or a compose file or chart values (image:) names
                              is pinned by digest (@sha256:...) and comes from a registry the project allows, in its
                              order (audit.image_policy.registries: Docker Hardened Images, dhi.io, first; then the
                              official images). A floating tag (python:3.15-slim, postgres:18-alpine, :latest) is
                              refused, with the image to use instead.
    python / python_problems  F-173: the one Python version (suites.json `python`): the Dockerfiles' python images,
                              pyproject.toml's requires-python and ruff target-version and .python-version follow it.
    rules                     what the crissp tools, AGENTS.md and the skill tell every agent, from the same values.

Standard library only.
"""

import fnmatch
import hashlib
import json
import os
import re
import shutil
import sys
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

SUITES = "crissp/testsuite/suites.json"
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))  # audit and gatekeep, imported when they are needed (audit imports this module)
# F-171: in a project, these are crissp's own (copied as they are by crissp init); the template's files with
# placeholders (the agreement, the backlog, suites.json) and the deploy settings are the product's to fill in
OWNED = (
    ("crissp/CRISSP.md", "CRISSP.md"),
    (".githooks/pre-commit", "template/githooks/pre-commit"),
    (".agents/skills/crissp/SKILL.md", "template/agents/skills/crissp/SKILL.md"),
    ("crissp/deploy/helm/app/templates/*", "deploy/helm/app/templates/*"),
)
DHI = "dhi.io"
OFFICIAL = "docker.io/library"
DEFAULT_REGISTRIES = [DHI, OFFICIAL]
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}$")
DHI_PROBE = "https://dhi.io/v2/"
VERSION = re.compile(r"^3\.\d+$")


# --- F-171: the files crissp owns ---


def is_engine(root: Path) -> bool:
    """The framework's own checkout: its engine is its crissp/ folder, nothing to compare."""
    return (Path(root) / "crissp" / "tool" / "server.py").is_file() and (Path(root) / "src" / "crissp").is_dir()


def owned(root: Path, engine: Path) -> list[tuple[str, Path]]:
    """(the project's file, crissp's own copy) for every file crissp owns that the project has or should have."""
    out = []
    for mine, theirs in OWNED:
        if "*" not in theirs:
            out.append((mine, engine / theirs))
            continue
        folder = (engine / theirs).parent
        for src in sorted(folder.glob(Path(theirs).name)) if folder.is_dir() else []:
            out.append((str(Path(mine).parent / src.name), src))
        mine_folder = Path(root) / Path(mine).parent
        for extra in sorted(mine_folder.glob(Path(mine).name)) if mine_folder.is_dir() else []:
            if not (folder / extra.name).exists():
                out.append((str(Path(mine).parent / extra.name), folder / extra.name))  # a file crissp's chart has not
    return out


def digest(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def drift(root: Path, engine: Path) -> list[str]:
    """Every crissp-owned file the project changed, or added where crissp's own are (the chart's templates); the
    framework's own checkout has nothing to drift."""
    if is_engine(root):
        return []
    out = []
    for rel, src in owned(root, engine):
        here = Path(root) / rel
        if here.is_file() and digest(here) != digest(src):  # a missing one is crissp repair's (missing, crissp-md)
            out.append(f"{rel} ({'added' if not src.exists() else 'changed'})")
    return out


def restore(root: Path, engine: Path) -> list[str]:
    """crissp's own copy of every drifted file back in place (a file crissp does not have is moved aside, never
    deleted: crissp/not-crissp/<path>); what it did."""
    done = []
    for rel, src in owned(root, engine):
        here = Path(root) / rel
        if not here.is_file() or digest(here) == digest(src):
            continue
        if src.exists():
            shutil.copyfile(src, here)
            shutil.copymode(src, here)
            done.append(f"{rel}: crissp's own again")
        else:
            aside = Path(root) / "crissp" / "not-crissp" / rel
            aside.parent.mkdir(parents=True, exist_ok=True)
            here.rename(aside)
            done.append(f"{rel}: not crissp's, moved to {aside.relative_to(root)} (yours to keep or remove)")
    return done


# --- F-173: the one Python version ---


def load(root: Path) -> dict:
    try:
        data = json.loads((Path(root) / SUITES).read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


PYTHON = "3.15"  # a fresh project's one Python, the newest stable CPython (not the one crissp runs on: uvx picks 3.12)


def python(root: Path) -> str | None:
    """The project's Python version (suites.json `python`, like 3.15), or None when it names none."""
    value = str(load(root).get("python") or "")
    return value if VERSION.match(value) else None


def _minor(text: str) -> str | None:
    m = re.search(r"(?<![\d.])(3\.\d+)", text)
    return m.group(1) if m else None


def python_problems(root: Path, conf: dict, image_list: list[str]) -> list[str]:
    """Every place that names another Python than the project's: a python image, pyproject.toml (requires-python,
    [tool.ruff] target-version), .python-version, and the audit's own audit.python."""
    want = python(root)
    if want is None:
        return []
    root = Path(root)
    out = [
        f"{image}: Python {_minor(tag)}, the project's is {want}"
        for image, name, tag in ((i, *split(i)[1:3]) for i in image_list)
        if name.rsplit("/", 1)[-1] == "python" and _minor(tag or "") not in (None, want)
    ]
    for pyproject in _own(root, "pyproject.toml"):
        out += _pyproject_problems(root, pyproject, want)
    for pin in _own(root, ".python-version"):
        have = pin.read_text().strip()
        if have and _minor(have) != want:
            out.append(f"{pin.relative_to(root)}: {have!r}, the project's Python is {want}")
    if conf.get("python") and str(conf["python"]) != want:
        out.append(f"{SUITES}: audit.python {conf['python']!r}, the project's Python is {want} (`python`)")
    return [f"{line} ({SUITES} `python`: one version everywhere)" for line in out]


def _own(root: Path, name: str) -> list[Path]:
    """The project's own files of this name: not in node_modules or a dot folder (.venv, .tox, .git)."""
    return [
        p
        for p in sorted(root.glob(f"**/{name}"))
        if "node_modules" not in p.parts and not any(part.startswith(".") for part in p.relative_to(root).parts[:-1])
    ]


def _pyproject_problems(root: Path, pyproject: Path, want: str) -> list[str]:
    try:
        data = tomllib.loads(pyproject.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return []
    rel, out = pyproject.relative_to(root), []
    needs = str((data.get("project") or {}).get("requires-python") or "")
    if needs and _minor(needs) != want:
        out.append(f"{rel}: requires-python {needs!r}, the project's Python is {want}")
    target = str(((data.get("tool") or {}).get("ruff") or {}).get("target-version") or "")
    if target and target != "py" + want.replace(".", ""):
        out.append(f"{rel}: [tool.ruff] target-version {target!r}, the project's Python is {want}")
    return out


# --- F-172: the images ---


def split(image: str) -> tuple[str, str, str | None, str | None]:
    """(registry, repository, tag, digest) of an image as Docker reads it: python:3.15 is docker.io, library/python."""
    rest, _, sha = image.partition("@")
    first = rest.split("/", 1)[0]
    if "/" in rest and ("." in first or ":" in first or first == "localhost"):
        registry, rest = rest.split("/", 1)
    else:
        registry = "docker.io"
    name, _, tag = rest.rpartition(":") if ":" in rest.rsplit("/", 1)[-1] else (rest, "", "")
    if registry == "docker.io" and "/" not in name:
        name = "library/" + name
    return registry, name, tag or None, sha or None


def allowed(image: str, registries: list[str]) -> bool:
    registry, name = split(image)[:2]
    where = f"{registry}/{name}"
    return any(where == r or where.startswith(r.rstrip("/") + "/") or fnmatch.fnmatch(where, r) for r in registries)


def policy(conf: dict) -> dict:
    """audit.image_policy. F-181: a project without one, or with one that is not an object, has the default (dhi.io,
    then the official images, by digest): the policy cannot be switched off by leaving it out (crissp repair writes it)."""
    found = conf.get("image_policy")
    if not isinstance(found, dict):
        found = {}
    registries = found.get("registries")
    return {
        "registries": [str(r) for r in registries]
        if isinstance(registries, list) and registries
        else DEFAULT_REGISTRIES,
        "digest": found.get("digest", True) is not False,
    }


def advice(image: str, registries: list[str], dhi: bool | None = None) -> str:
    """The image to use instead: Docker's hardened one when dhi.io is allowed (and not known unreachable), else the
    official one; always a version tag pinned by digest, with the command that prints the digest."""
    registry, name, tag, _ = split(image)
    short, tag = name.removeprefix("library/"), tag if tag and tag != "latest" else "<version>"
    if DHI in registries and dhi is not False and registry in ("docker.io", DHI):
        target, first = f"{DHI}/{short}:{tag}", "after `docker login dhi.io` (a free Docker account), "
    else:
        target = f"{short}:{tag}" if registry == "docker.io" else f"{registry}/{name}:{tag}"
        first = "dhi.io does not answer here, so the official image: " if dhi is False else ""
    return f"use {target}@sha256:<digest> ({first}`docker buildx imagetools inspect {target}` prints it)"


def found(root: Path, conf: dict) -> tuple[list[str], set[str]]:
    """(every image the audit's places name, the ones a compose file builds itself): the audit's own reading."""
    import audit  # the audit's parsers: imported here, so audit can import this module

    built = set()
    for name in conf.get("images", []):
        path = Path(root) / name
        if path.is_file():
            built |= set(audit.built_here(path.read_text()).values())
    return audit.images(Path(root), conf), built


def image_problems(
    root: Path, conf: dict, image_list: list[str], built: set[str], dhi: bool | None = None
) -> list[str]:
    """Every image that is not pinned by digest, or comes from a registry the project does not allow; the images a
    compose file builds itself (built) are the product's own."""
    rules = policy(conf)
    out = []
    for image in image_list:
        if image in built or image == "scratch":
            continue
        why = []
        if rules["digest"] and not DIGEST.search(image):
            why.append("not pinned by digest")
        if not allowed(image, rules["registries"]):
            why.append(f"not from {', '.join(rules['registries'])}")
        if why:
            out.append(f"image {image}: {' and '.join(why)}: {advice(image, rules['registries'], dhi)}")
    return out


def reachable(url: str = DHI_PROBE, opener=urllib.request.urlopen) -> bool:
    """Whether a registry answers at all (401 is an answer: it wants a login)."""
    try:
        with opener(url, timeout=5):  # a fixed https address
            return True
    except urllib.error.HTTPError:
        return True
    except (OSError, ValueError):
        return False


# --- what every agent is told ---


def rules(root: Path) -> list[str]:
    """The rules every agent gets (the crissp tools' brief and instructions, AGENTS.md and the skill say the same)."""
    want = python(root)
    return [
        f"Python {want} everywhere: Dockerfiles, requires-python, ruff target-version, .python-version (suites.json "
        "`python`); a commit with another is refused."
        if want
        else "Python: the project names none yet (suites.json `python`); ask the product owner which one.",
        "Base images: Docker Hardened Images (dhi.io) first, else the official image; always a version tag pinned by "
        "digest (@sha256:...), never a floating tag or latest. The crissp tool `images` gives the one to use.",
        "crissp's own files (crissp/CRISSP.md, .githooks/pre-commit, .agents/skills/crissp/SKILL.md, the deploy chart's "
        "templates) are never edited: the product's settings go in its own files (deploy.json, values.yaml, "
        "suites.json). A commit that changes them is refused; `crissp repair --yes` puts crissp's back.",
        "Ask the product owner first, every time: docker compose down -v, docker rmi or a volume prune (they delete "
        "data), and accepting a CVE (one entry per CVE, with its own why and the image it holds for).",
    ]


def commit_problems(root: Path, engine: Path) -> list[str]:
    """What stops a commit: crissp's own files changed, another Python, images off the policy (no network)."""
    conf = load(root).get("audit") or {}
    image_list, built = found(root, conf)
    out = [f"{f}: crissp's own file; `crissp repair --yes` puts it back" for f in drift(root, engine)]
    out += python_problems(root, conf, image_list)
    out += image_problems(root, conf, image_list, built)
    return out


# --- F-175: the agents' own tools refuse what the commit would refuse ---

REPAIR = "crissp repair --yes puts crissp's own back"
# never written by an agent's own tools: (pattern, what to use instead)
TOOLS_ONLY = (
    (
        "crissp/backlog/*",
        "the crissp tools: finding, decision, epic, feature and item write the backlog (backlog reads it)",
    ),
    ("crissp/testsuite/results/*", "the checks write the results: the crissp tools run and status"),
    (
        "crissp/testsuite/*baseline.json",
        "the steps write their baselines (the crissp tool run, with check); a looser one is the product owner's",
    ),
    ("crissp/testsuite/approvals.json", "crissp approve writes it, after the product owner's own yes"),
    ("crissp/CRISSP.md", REPAIR),
    (".githooks/*", REPAIR),
    (".agents/skills/crissp/*", REPAIR),
    ("crissp/deploy/helm/app/templates/*", REPAIR + "; the product's settings go in values.yaml and deploy.json"),
    (".mcp.json", REPAIR),
    (".vibe/hooks.toml", REPAIR),
    (".vibe/config.toml", REPAIR),
    (".claude/settings.json", REPAIR + " (its guard); your own settings: ask the product owner"),
)
# the product owner's files: an agent's own tools ask them first (the agreement, the configuration, the UX team, the
# deploy settings, the gates' configuration: lib/gatekeep.py)
ASK_FIRST = ("crissp/*", "CLAUDE.md", "AGENTS.md")
PROTECTED = tuple(p for p, _ in TOOLS_ONLY)
WRITE_TOOLS = re.compile(r"(?i)^(?:file_system\.)?(write|write_file|edit|multiedit|notebookedit|search_replace)$")
SHELL_TOOLS = re.compile(r"(?i)^(?:file_system\.)?(bash|git_bash|powershell|process_start)$")
WRITES = re.compile(
    r"(\bsed\b[^|;&]*\s-i|\bperl\b[^|;&]*\s-i|>>?|\btee\b|\bmv\b|\bcp\b|\brm\b|\btruncate\b|\bpatch\b|"
    r"\bgit\s+(?:checkout|restore)\b|\bchmod\b|\bln\b|\binstall\b|\bdd\b|\bpython3?\b[^|;&]*\bopen\()"
)
ENGINE_RUN = re.compile(r"[\\/]crissp[\\/]engine[\\/]|[\\/]uv[\\/](?:cache[\\/])?archive-v\d+[\\/]\S*crissp")
DATA_LOSS = re.compile(
    r"\bdocker(?:-compose|\s+compose)\b[^|;&]*\bdown\b[^|;&]*\s(?:-v|--volumes)\b|\bdocker\s+(?:rmi|image\s+rm|"
    r"volume\s+(?:rm|prune)|system\s+prune|image\s+prune)\b"
)
APPROVE = re.compile(r"\bgatekeep\b|\basked\.py\b")  # the gatekeeper by hand: its yes could be the agent's own
# where Claude Code and Vibe keep the sessions, and so the product owner's answers crissp approve reads (F-187)
SESSION_LOGS = re.compile(r"\.claude[\\/]+projects\b|[\\/]logs[\\/]+session[\\/]+unified\b")
FORGES = re.compile(
    rf"(?:{WRITES.pattern})[^\n]*(?:{SESSION_LOGS.pattern})|(?:{SESSION_LOGS.pattern})[^\n]*(?:{WRITES.pattern})"
)
LOGS_WHY = (
    "the session logs hold the product owner's answers (crissp approve reads its yes there): "
    "an agent never writes them."
)


def _norm(rel: str) -> str:
    return rel.replace("\\", "/").removeprefix("./")


def tools_only(rel: str) -> str | None:
    """What to use instead of an agent's own tools for this file, or None when they may write it."""
    rel = _norm(rel)
    return next((use for pattern, use in TOOLS_ONLY if fnmatch.fnmatchcase(rel, pattern)), None)


def ask_first(rel: str) -> str | None:
    """Why the product owner is asked first (their file, or a gate's configuration), or None."""
    rel = _norm(rel)
    if any(fnmatch.fnmatchcase(rel, pattern) for pattern in ASK_FIRST):
        return "the product owner's (the agreement, the configuration, the UX team, the deploy settings)"
    import gatekeep  # a module of this folder, loaded when it is needed

    gate = gatekeep.gate_of(rel)
    return f"a gate's configuration ({gate})" if gate else None


def relative(path: str, root: Path) -> str | None:
    """A tool's path as the project names it, or None when it is outside the project."""
    p = Path(path)
    p = p if p.is_absolute() else Path(root) / p
    try:
        return str(Path(os.path.abspath(p)).relative_to(Path(os.path.abspath(root)))).replace("\\", "/")
    except ValueError:
        return None


def verdict(event: dict, root: Path) -> tuple[str, str] | None:
    """("deny" or "ask", why) for an agent's tool call, or None: a write into what only crissp writes (with the crissp
    tool to use), into the product owner's files (asked first), a shell command that writes there, runs crissp's
    engine from uv's cache, approves a gate or deletes data."""
    name, args = str(event.get("tool_name") or ""), event.get("tool_input") or {}
    if not isinstance(args, dict):
        return None
    if WRITE_TOOLS.match(name):
        return file_verdict(str(args.get("file_path") or args.get("path") or args.get("notebook_path") or ""), root)
    if SHELL_TOOLS.match(name):
        return shell_verdict(str(args.get("command") or ""), root)
    return None


def file_verdict(path: str, root: Path) -> tuple[str, str] | None:
    """An agent's file tool writing this path."""
    rel = relative(path, root)
    if not rel or rel.startswith(".."):
        return ("deny", f"{path}: {LOGS_WHY}") if SESSION_LOGS.search(path.replace("\\", "/")) else None
    use = tools_only(rel)
    if use:
        return "deny", f"{rel} is not written by hand: {use}."
    why = ask_first(rel)
    if why:
        return "ask", (
            f"{rel} is {why}: the product owner says yes first, and a commit that loosens a gate "
            "needs their `crissp approve`."
        )
    return None


REFUSED = (
    (
        DATA_LOSS,
        "this deletes data (volumes or images): only the product owner runs it. Ask them, with what "
        "it deletes; `docker compose down` without -v keeps the data.",
    ),
    (
        APPROVE,
        "this runs the gatekeeper by hand: approving a change to the gates is the product owner's. Run "
        '`crissp approve <file> --why "..."`: it says the one question to ask them with your question tool.',
    ),
    (FORGES, LOGS_WHY),
    (
        ENGINE_RUN,
        "this runs crissp's engine by hand: use the crissp tools (run, status, brief, stage, images) "
        "or the crissp command (`crissp check`, `crissp repair`), the version the project pins.",
    ),
)


def shell_verdict(command: str, root: Path) -> tuple[str, str] | None:
    """An agent's shell command: refused when it deletes data, approves a gate, runs the engine by hand, or writes
    into what crissp or the product owner owns."""
    why = next((why for pattern, why in REFUSED if pattern.search(command)), None)
    if why:
        return "deny", why
    touched = (
        [rel for rel in _paths_in(command, root) if tools_only(rel) or ask_first(rel)] if WRITES.search(command) else []
    )
    if not touched:
        return None
    use = tools_only(touched[0])
    return "deny", (
        f"this shell command writes {touched[0]}: "
        + (f"{use}." if use else "edit it with your file tools, so the product owner sees and approves it.")
    )


def _paths_in(command: str, root: Path) -> list[str]:
    out = []
    for token in re.findall(r"[\w./\\*-]+", command):
        rel = relative(token, root) if "/" in token or "." in token else None
        if rel and not rel.startswith(".."):
            out.append(rel)
    return out


def answer(event: dict, root: Path) -> tuple[str, int]:
    """(stdout, exit code) for a pre-tool hook: Claude Code's (PreToolUse: permissionDecision deny or ask) or Vibe's
    (pre_tool: deny; Vibe asks for the product owner's files itself, through sensitive_patterns)."""
    found = verdict(event, root)
    if found is None:
        return "", 0
    decision, why = found
    if event.get("hook_event_name") == "PreToolUse":
        out = {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": decision,
                "permissionDecisionReason": why,
            }
        }
    elif decision == "ask":
        return "", 0  # Vibe: its sensitive_patterns (.vibe/config.toml) ask the product owner
    else:
        out = {"decision": "deny", "reason": why}
    return json.dumps(out), 0


def claude_rule(pattern: str) -> str:
    return pattern.replace("/*", "/**")


CLAUDE_DENY = [f"{tool}({claude_rule(p)})" for p in PROTECTED for tool in ("Edit", "Write")]
CLAUDE_MATCH = "Edit|Write|MultiEdit|NotebookEdit|Bash"
HOOK_NAME = "crissp-guard"
VIBE_ASK = [
    "**/.env",
    "**/.env.*",
    "**/.envrc",
    "crissp/**",
    "CLAUDE.md",
    "AGENTS.md",
    "**/pyproject.toml",
    "**/eslint.config.*",
    "**/stylelint.config.*",
    "**/tsconfig*.json",
    "**/.semgrepignore",
    "**/.gitleaks.toml",
    "**/.trivyignore*",
    ".github/workflows/*",
]


def guard_command(command: str, args: list[str]) -> str:
    """The shell line that runs `crissp guard` the way the project starts its crissp (uvx with the pin)."""
    return " ".join(json.dumps(x) if " " in x else x for x in [command, *[a for a in args if a != "mcp"], "guard"])


def vibe_hooks(line: str) -> str:
    """.vibe/hooks.toml: crissp's pre_tool guard for Vibe (strict: a guard that fails blocks)."""
    return (
        "# C.R.I.S.S.P.: before every tool call, `crissp guard` refuses a write into what only crissp writes (the\n"
        "# backlog, crissp's own files), its engine run by hand and commands that delete data (F-175). Written by crissp\n"
        "# init and crissp repair --yes; not in git. The product owner's files ask first: .vibe/config.toml.\n"
        f'[[hooks]]\nname = "{HOOK_NAME}"\ntype = "pre_tool"\nmatch = "*"\nstrict = true\ntimeout = 30\n'
        f"command = {json.dumps(line)}\n"
    )


def claude_settings(data: dict, line: str) -> dict:
    """.claude/settings.json with crissp's guard: the deny rules and the PreToolUse hook added (the project's own
    settings stay; a crissp guard that is there already is replaced, never doubled)."""
    out = dict(data)
    permissions = dict(out.get("permissions") or {})
    deny = list(permissions.get("deny") or [])
    permissions["deny"] = deny + [d for d in CLAUDE_DENY if d not in deny]
    out["permissions"] = permissions
    hooks = dict(out.get("hooks") or {})
    pre = [h for h in hooks.get("PreToolUse") or [] if not _is_guard(h)]
    pre.append({"matcher": CLAUDE_MATCH, "hooks": [{"type": "command", "command": line, "timeout": 30}]})
    hooks["PreToolUse"] = pre
    out["hooks"] = hooks
    return out


def _is_guard(entry) -> bool:
    return isinstance(entry, dict) and any(
        isinstance(h, dict) and str(h.get("command", "")).endswith(" guard") and "crissp" in str(h.get("command", ""))
        for h in entry.get("hooks") or []
    )
