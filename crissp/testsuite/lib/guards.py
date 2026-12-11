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

import dataclasses
import fnmatch
import hashlib
import itertools
import json
import os
import re
import shutil
import sys
import tempfile
import tomllib
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(
    0, str(Path(__file__).resolve().parent)
)  # audit and gatekeep, imported when needed (audit imports this)
import limits  # E11-F4-01: the one table of the limits every agent is told

SUITES = "crissp/testsuite/suites.json"
HERE = Path(__file__).resolve().parent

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
        readable_code(),
    ]


def readable_code() -> str:
    """E11-F4-01: the limits from the one table (lib/limits.py), and how code stays within them the first time."""
    hard = {name: limit.hard for name, limit in limits.CRISSP.items()}
    return (
        f"Readable code: a function at most complexity {hard['ccn']}, cognitive complexity {hard['cognitive']}, "
        f"{hard['nloc']} lines, nesting {hard['nesting']}, {hard['params']} parameters (more: one typed object); a "
        f"file at most {hard['file_lines']} lines, a React component one job and at most {hard['component_lines']} "
        "lines (suites.json `complexity` may only be stricter). Name the design first (each unit, its layer, its "
        "tests), then test first; guard clauses, a table instead of an if/else chain; a function you touch leaves "
        "simpler. The commit hook refuses what breaks them; never a disable comment, noqa or raised limit."
    )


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
# the product owner's files: an agent's own tools ask them first. F-196: the files crissp init lays down in crissp/
# (the template's: the agreement, the configuration, the UX team) and the deploy settings, never every file under
# crissp/ (a project keeps its own journeys, deploy tests and scans there); the gates' configuration: lib/gatekeep.py
TEMPLATE = HERE.parent.parent / "template" / "crissp"
ASK_FIRST = (
    "CLAUDE.md",
    "AGENTS.md",
    "crissp/deploy/*",
    *sorted(f"crissp/{p.relative_to(TEMPLATE).as_posix()}" for p in TEMPLATE.rglob("*") if p.is_file()),
)
WORKTREES = ".claude/worktrees/agent-*"  # F-196: an agent's own worktree, its own checkout (its commit is guarded)
PROTECTED = tuple(p for p, _ in TOOLS_ONLY)
WRITE_TOOLS = re.compile(r"(?i)^(?:file_system\.)?(write|write_file|edit|multiedit|notebookedit|search_replace)$")
SHELL_TOOLS = re.compile(r"(?i)^(?:file_system\.)?(bash|git_bash|powershell|process_start)$")
# the whole command's patterns: what the guard and the tripwire fall back on when a command cannot be read for sure
WRITES = re.compile(
    r"(\bsed\b[^|;&]*\s-i|\bperl\b[^|;&]*\s-i|>>?|\btee\b|\bmv\b|\bcp\b|\brm\b|\btruncate\b|\bpatch\b|"
    r"\bgit\s+(?:checkout|restore)\b|\bchmod\b|\bln\b|\binstall\b|\bdd\b|\bpython3?\b[^|;&]*\bopen\(|--output\b)"
)
ENGINE_RUN = re.compile(r"[\\/]crissp[\\/]engine[\\/]|[\\/]uv[\\/](?:cache[\\/])?archive-v\d+[\\/]\S*crissp")
DATA_LOSS = re.compile(
    r"\bdocker(?:-compose|\s+compose)\b[^|;&]*\bdown\b[^|;&]*\s(?:-v|--volumes)\b|\bdocker\s+(?:rmi|image\s+rm|"
    r"volume\s+(?:rm|prune)|system\s+prune|image\s+prune)\b"
)
APPROVE = re.compile(r"\bgatekeep\b|\basked\.py\b")  # the gatekeeper by hand: its yes could be the agent's own
ANSWERS = re.compile(
    r"\byes\s*(?:[\"']?\w*[\"']?\s*)?\||\|\s*yes\b|(?:echo|printf)\s+[\"']?(?:y|yes|approve)\b[^|]*\||"
    r"\bcrissp\S*\s+(?:repair|init)\b[^\n;&|]*--yes\b"
)
OTHER_CRISSP = re.compile(r"\bcrissp@latest\b")
NO_VERIFY = re.compile(r"--no-verify\b|\bcommit\s+(?:-\w+\s+)*-\w*n\w*\b|\bHUSKY(?:_SKIP_HOOKS)?=")
HOOKS_PATH = re.compile(r"(?i)core\.hooksPath")
# where Claude Code and Vibe keep the sessions, and so the product owner's answers crissp approve reads (F-187); F-196:
# Claude's memory notes (~/.claude/projects/<project>/memory/) are no session log
SESSION_LOGS = re.compile(
    r"\.claude[\\/]+projects\b(?![\\/]+[^\\/\s]+[\\/]+memory(?:[\\/]|$))|[\\/]logs[\\/]+session[\\/]+unified\b"
)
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


def protected(rel: str) -> bool:
    """Whether an agent's write of this project path is refused or asked: crissp's, the product owner's or a gate's.
    A glob (a folder deleted whole: crissp/backlog/*) is when it covers such a file; an agent's worktree never is."""
    rel = _norm(rel)
    if fnmatch.fnmatchcase(rel, WORKTREES + "/*"):
        return False
    if tools_only(rel) or ask_first(rel):
        return True
    return "*" in rel and any(fnmatch.fnmatchcase(p, rel) for p in (*PROTECTED, *ASK_FIRST))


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
    if not protected(rel):
        return None
    use = tools_only(rel)
    if use:
        return "deny", f"{rel} is not written by hand: {use}."
    return "ask", (
        f"{rel} is {ask_first(rel)}: the product owner says yes first, and a commit that loosens a gate "
        "needs their `crissp approve`."
    )


HOOK_WHY = (
    "this skips the git hook (--no-verify, -n, core.hooksPath, HUSKY=0): the lint before every commit is never "
    "skipped. Commit with the hook on and fix what it says; crissp check and CI run the same lint."
)
REFUSED = {
    "deletes-data": "this deletes data (volumes or images): only the product owner runs it. Ask them, with what "
    "it deletes; `docker compose down` without -v keeps the data.",
    "approves": "this runs the gatekeeper by hand: approving a change to the gates is the product owner's. Run "
    '`crissp approve <file> --why "..."`: it says the one question to ask them with your question tool.',
    "forges-answer": LOGS_WHY,
    "engine-by-hand": "this runs crissp's engine by hand: use the crissp tools (run, status, brief, stage, images) "
    "or the crissp command (`crissp check`, `crissp repair`), the version the project pins.",
    "no-verify": HOOK_WHY,
    "hooks-path": HOOK_WHY,
}


def shell_verdict(command: str, root: Path) -> tuple[str, str] | None:
    """An agent's shell command: refused when it deletes data, approves a gate, writes the session logs, runs the
    engine by hand, skips the git hook (F-191), or writes into what crissp or the product owner owns (F-192, F-196:
    what it does, read by tricks, never the words it only names)."""
    found = tricks(command, root)
    keys = {key for key, _ in found}
    why = next((why for key, why in REFUSED.items() if key in keys), None)
    if why:
        return "deny", why
    touched = [rel for key, rel in found if key == "writes"]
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


# --- F-192, F-196: one reader of shell commands, for the guard and the tripwire (lib/tripwire.py) ---
# A command is read as bash reads it: its here-documents and substitutions ($( ), backticks, <( ), >( )) apart, then
# its quotes, its simple commands (at ; && || | & and new lines), their redirections, the VAR=value before them, the
# wrappers in front (sudo, env, timeout, uvx) and the folder a cd moved to. What it cannot read for sure (an unclosed
# quote, substitution or here-document, a redirection to nothing) is None: the command is then judged whole, by the
# patterns above (when unsure, refuse).

MARK = "\x00"
HEREDOC = re.compile(r"(?<!<)<<(-?)[ \t]*(?:'([^'\n]*)'|\"([^\"\n]*)\"|\\?([\w.-]+))")
REDIRECTS = ("&>>", "&>", ">>", ">|", ">&", "<>", "<&", "<<<", ">", "<")
WRITE_REDIRECTS = {"&>>", "&>", ">>", ">|", ">&", "<>", ">"}
OPS = ("&&", "||", ";;", "|&", ";&", ";", "|", "&", "(", ")")
ASSIGN = re.compile(r"^([A-Za-z_]\w*)=(.*)$", re.DOTALL)
VARIABLE = re.compile(r"\$(?:\{(\w+)\}|(\w+))")
KEYWORDS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "time"}
# a wrapper runs the command after it: (the options that take a value)
WRAPPERS = {
    "sudo": ("-u", "-g", "-C", "-h", "-p", "-U"),
    "env": ("-u", "-C", "-S", "--unset", "--chdir"),
    "timeout": ("-s", "-k", "--signal", "--kill-after"),
    "nice": ("-n", "--adjustment"),
    "nohup": (),
    "command": (),
    "builtin": (),
    "exec": ("-a",),
    "xargs": ("-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "--max-args", "--max-procs", "--delimiter"),
    "uvx": (
        "--from",
        "--with",
        "--with-requirements",
        "--with-editable",
        "--python",
        "-p",
        "--index",
        "--index-url",
        "--extra-index-url",
        "--directory",
        "--project",
        "--env-file",
        "-w",
    ),
}
UV_RUN = WRAPPERS["uvx"]


@dataclasses.dataclass
class Command:
    """One simple command: its words as typed, the command they run (name, args: after the wrappers), the variables
    it gets, where its redirections write, the folder it runs in, what it reads on stdin (a file or a here-document's
    body) and whether its output is piped into the next one."""

    words: list[str]
    name: str
    args: list[str]
    env: dict[str, str]
    targets: list[str]
    cwd: Path
    stdin: str | None = None
    body: str | None = None
    piped: bool = False


def make(words: list[str], cwd: Path, env: dict | None = None, **more) -> Command:
    head, args, extra = _unwrap(words)
    name = re.split(r"[=@<>!~\[]", os.path.basename(head))[0]  # uvx crissp==<version> runs crissp
    return Command(list(words), name, args, {**(env or {}), **extra}, more.pop("targets", []), cwd, **more)


def _skip_options(words: list[str], with_value: tuple) -> list[str]:
    while words and words[0].startswith("-"):
        if words[0] == "--":
            return words[1:]
        words = words[2:] if words[0] in with_value else words[1:]
    return words


def _unwrap(words: list[str]) -> tuple[str, list[str], dict[str, str]]:
    """(the command a line runs, its arguments, the variables a wrapper set), past the keywords and wrappers."""
    env: dict[str, str] = {}
    while words:
        head = os.path.basename(words[0])
        if head in KEYWORDS:
            words = words[1:]
            continue
        if head == "uv" and words[1:2] == ["run"]:
            head, words = "uvx", words[1:]
        if head not in WRAPPERS:
            break
        words = _skip_options(words[1:], WRAPPERS[head])
        while head == "env" and words and ASSIGN.match(words[0]):
            key, value = ASSIGN.match(words[0]).groups()
            env[key], words = value, words[1:]
        if head == "timeout":
            words = words[1:]  # the duration
    return (words[0] if words else ""), words[1:], env


def commands(command: str, cwd: Path) -> list[Command] | None:
    """The simple commands of a shell command, in order (a substitution's after its line), or None when crissp
    cannot read it for sure."""
    found = _heredocs(command)
    if found is None:
        return None
    text, bodies = found
    return _read(text, bodies, Path(cwd), {}, {})


def _heredocs(command: str) -> tuple[str, list[str]] | None:
    """The command without its here-documents' bodies (each operator a mark), and the bodies."""
    lines, out, bodies = command.split("\n"), [], []
    i = 0
    while i < len(lines):
        found: list[tuple[bool, str]] = []

        def mark(m: re.Match, found=found) -> str:
            found.append((m.group(1) == "-", m.group(2) or m.group(3) or m.group(4) or ""))
            return f" {MARK}H{len(bodies) + len(found) - 1}{MARK} "

        out.append(HEREDOC.sub(mark, lines[i]))
        i += 1
        for strip, delimiter in found:
            body = []
            while i < len(lines) and (lines[i].lstrip("\t") if strip else lines[i]) != delimiter:
                body.append(lines[i])
                i += 1
            if i == len(lines):
                return None  # never closed: what follows could be a command
            bodies.append("\n".join(body))
            i += 1
    return "\n".join(out), bodies


def _closing(text: str, i: int) -> int | None:
    """Where the substitution that starts at i ends (its ) or backtick)."""
    if text[i] == "`":
        end = text.find("`", i + 1)
        return end if end >= 0 else None
    depth, j, quote = 1, i + 2, ""
    while j < len(text):
        c = text[j]
        if c == "\\" and quote != "'":
            j += 2
            continue
        if c in "'\"" and quote in ("", c):
            quote = "" if quote else c
        elif not quote and c in "()":
            depth += 1 if c == "(" else -1
            if depth == 0:
                return j
        j += 1
    return None


def _starts_substitution(text: str, i: int, quote: str) -> bool:
    if quote == "'":
        return False
    return text[i] == "`" or text.startswith("$(", i) or (not quote and text.startswith(("<(", ">("), i))


def _substitutions(text: str) -> tuple[str, list[str]] | None:
    """The text with each substitution a mark, and what they run."""
    out, subs, i, quote = [], [], 0, ""
    while i < len(text):
        c = text[i]
        if c == "\\" and quote != "'":
            out.append(text[i : i + 2])
            i += 2
            continue
        if _starts_substitution(text, i, quote):
            end = _closing(text, i)
            if end is None:
                return None
            subs.append(text[i + (1 if c == "`" else 2) : end])
            out.append(f"{MARK}S{len(subs) - 1}{MARK}")
            i = end + 1
            continue
        if c in "'\"" and quote in ("", c):
            quote = "" if quote else c
        out.append(c)
        i += 1
    return "".join(out), subs


def _quoted(text: str, i: int) -> tuple[str | None, int]:
    """A quoted part of a word (or one escaped character) and where the text goes on; None when it is not closed."""
    if text[i] == "\\":
        return text[i + 1 : i + 2], i + 2
    if text[i] == "'":
        end = text.find("'", i + 1)
        return (None, i) if end < 0 else (text[i + 1 : end], end + 1)
    out, j = [], i + 1
    while j < len(text) and text[j] != '"':
        if text[j] == "\\" and text[j + 1 : j + 2] in ('"', "\\", "$", "`", "\n"):
            out.append(text[j + 1].replace("\n", ""))
            j += 2
        else:
            out.append(text[j])
            j += 1
    return (None, j) if j >= len(text) else ("".join(out), j + 1)


def _operator(text: str, i: int) -> tuple[str, str] | None:
    redirect = next((r for r in REDIRECTS if text.startswith(r, i)), None)
    if redirect:
        return "redir", redirect
    op = next((o for o in OPS if text.startswith(o, i)), None)
    return ("op", op) if op else None


def _tokens(text: str) -> list[tuple[str, str]] | None:
    """The words ("w"), operators ("op": a new line is ;) and redirections ("redir") of a text, its quotes gone."""
    tokens: list[tuple[str, str]] = []
    word: list[str] | None = None
    i = 0
    while i < len(text):
        c = text[i]
        op = _operator(text, i) if c not in "'\"\\" else None
        if text.startswith("\\\n", i):
            i += 2  # a line that goes on
        elif c in " \t\n" or op or (c == "#" and word is None):
            _end_word(tokens, word, op)
            word = None
            i = _after_separator(text, i, op, tokens)
        else:
            part, i = _quoted(text, i) if c in "'\"\\" else (c, i + 1)
            if part is None:
                return None
            word = (word or []) + [part]
    _end_word(tokens, word, None)
    return tokens


def _end_word(tokens: list, word: list[str] | None, op: tuple[str, str] | None) -> None:
    if word is not None and not (op and op[0] == "redir" and "".join(word).isdigit()):  # 2> : its file descriptor
        tokens.append(("w", "".join(word)))


def _after_separator(text: str, i: int, op: tuple[str, str] | None, tokens: list) -> int:
    """Where the text goes on after a space, an operator, a new line (a ;) or a comment."""
    if op:
        tokens.append(op)
        return i + len(op[1])
    if text[i] == "#":
        end = text.find("\n", i)
        return end if end >= 0 else len(text)
    if text[i] == "\n":
        tokens.append(("op", ";"))
    return i + 1


def _expand(word: str, scope: dict, cwd: Path) -> str:
    """$NAME and ${NAME} the command set before (and HOME, TMPDIR, USER, PWD), and a leading ~."""

    def value(m: re.Match) -> str:
        key = m.group(1) or m.group(2)
        if key in scope:
            return scope[key]
        if key == "PWD":
            return str(cwd)
        return os.environ.get(key, m.group(0)) if key in ("HOME", "TMPDIR", "USER") else m.group(0)

    word = VARIABLE.sub(value, word)
    return os.path.expanduser(word) if word.startswith("~") else word


def _simple(part: list[tuple[str, str]], bodies: list[str], cwd: Path, scope: dict, exported: dict, piped: bool):
    """One simple command from its tokens: a Command, [] for none (a plain VAR=value), None when unsure."""
    words, targets, more = [], [], {}
    i = 0
    while i < len(part):
        kind, value = part[i]
        if kind == "redir":
            if i + 1 == len(part) or part[i + 1][0] != "w":
                return None
            target = _expand(part[i + 1][1], scope, cwd)
            if value == "<":
                more["stdin"] = target
            elif value in WRITE_REDIRECTS and not (value == ">&" and (target.isdigit() or target == "-")):
                targets.append(target)
            i += 2
            continue
        heredoc = re.fullmatch(f"{MARK}H(\\d+){MARK}", value)
        if heredoc:
            more["body"] = bodies[int(heredoc.group(1))]
        else:
            words.append(_expand(value, scope, cwd))
        i += 1
    env = {}
    while words and ASSIGN.match(words[0]):
        key, value = ASSIGN.match(words.pop(0)).groups()
        env[key] = value
    if not words and not targets:
        scope.update(env)
        return []
    return make(words, cwd, {**exported, **env}, targets=targets, piped=piped, **more)


def _parts(tokens: list[tuple[str, str]]):
    part: list[tuple[str, str]] = []
    for kind, value in tokens:
        if kind == "op":
            yield part, value in ("|", "|&")
            part = []
        else:
            part.append((kind, value))
    yield part, False


def _read(text: str, bodies: list[str], cwd: Path, scope: dict, exported: dict) -> list[Command] | None:
    found = _substitutions(text)
    tokens = _tokens(found[0]) if found else None
    if tokens is None:
        return None
    out: list[Command] = []
    for part, piped in _parts(tokens):
        cmd = _simple(part, bodies, cwd, scope, exported, piped)
        if cmd is None:
            return None
        if cmd:
            out.append(cmd)
            cwd, more = _follow(cmd, cwd, scope, exported)
            if more is None:
                return None
            out += more
    for sub in found[1]:
        more = _read(sub, bodies, cwd, scope, exported)
        if more is None:
            return None
        out += more
    return out


def _follow(cmd: Command, cwd: Path, scope: dict, exported: dict) -> tuple[Path, list[Command] | None]:
    """What a command changes for the ones after it (export, cd), and what a shell's -c or eval runs."""
    if cmd.name == "export":
        for key, value in (ASSIGN.match(a).groups() for a in cmd.args if ASSIGN.match(a)):
            scope[key] = exported[key] = value
    if cmd.name in ("cd", "pushd") and cmd.args and _known(cmd.args[-1]):
        cwd = Path(_resolve(cmd.args[-1], cwd))
    inner = _inner(cmd)
    return cwd, ([] if inner is None else commands(inner, cwd))


def _inner(cmd: Command) -> str | None:
    """The command line a shell's -c or eval runs."""
    if cmd.name == "eval":
        return " ".join(cmd.args)
    if cmd.name in SHELLS and "-c" in cmd.args[:-1]:
        return cmd.args[cmd.args.index("-c") + 1]
    return None


def _known(word: str) -> bool:
    return "$" not in word and MARK not in word


def _resolve(target: str, cwd: Path) -> str:
    return os.path.normpath(os.path.join(cwd, os.path.expanduser(target)))


# --- what a simple command writes ---

SHELLS = {"bash", "sh", "zsh", "dash", "ksh"}
READERS = {
    *("cat", "head", "tail", "less", "more", "ls", "grep", "egrep", "fgrep", "rg", "ag", "wc", "diff", "cmp", "file"),
    *("stat", "du", "df", "tree", "jq", "sort", "uniq", "cut", "tr", "nl", "column", "paste", "join", "comm", "fold"),
    *("echo", "printf", "test", "[", "[[", "true", "false", ":", "cd", "pushd", "popd", "pwd", "which", "type", "for"),
    *("basename", "dirname", "realpath", "readlink", "sha256sum", "sha1sum", "shasum", "md5", "md5sum", "xxd", "od"),
    *("hexdump", "strings", "sleep", "date", "printenv", "export", "set", "unset", "source", ".", "wait", "kill"),
    *("pkill", "ps", "pgrep", "lsof", "curl", "wget", "kubectl", "helm", "open", "case", "esac", "read", "local"),
    *("declare", "shift", "return", "exit", "break", "continue", "trap", "id", "whoami", "hostname", "uname", "fi"),
    *("done", "}", "yes", "seq", "expr", "mkdir", "gh", "crissp", "", "bc", "tput", "clear", "history", "ulimit"),
}
# a reader's options that write a file: (the option, the file after it or after its =)
READER_OUTPUT = {
    "sort": ("-o", "--output"),
    "curl": ("-o", "--output"),
    "wget": ("-O", "--output-document", "-o", "--output-file", "-a", "--append-output"),
    "less": ("-o", "-O", "--log-file", "--LOG-FILE"),
}
OUTPUT = ("--output", "--output-file", "--output-document", "--log-file")  # any command's
RUNS_MORE = ("--pre",)  # a reader's option that runs another command: what that writes is not known
CODE_FLAGS = ("-c", "-e", "--eval", "-p", "--print")
CODE_RUNNERS = {"node", "ruby", "deno", "bun"}
CODE_WRITES = re.compile(
    r"\bopen\([^)]*,\s*(?:mode\s*=\s*)?['\"][^'\"]*[wax+]|\.open\(\s*['\"][^'\"]*[wax+]|\.write_(?:text|bytes)\("
    r"|\bshutil\.(?:copy\w*|move|rmtree)\(|\bos\.(?:remove|unlink|rename|replace|truncate|rmdir)\("
    r"|\.(?:unlink|rename|touch|rmdir)\(|\b(?:write|append)FileSync\(|\bfs\.(?:writeFile|appendFile|rm|unlink|rename"
    r"|copyFile)\w*\("
)
LITERAL = re.compile(r"(['\"])([^'\"\n]+)\1")
GIT_GLOBAL = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env")
GIT_PATHLESS = {
    *("diff", "log", "show", "status", "grep", "ls-tree", "ls-files", "blame", "rev-parse", "rev-list", "describe"),
    *("branch", "tag", "fetch", "remote", "config", "shortlog", "cat-file", "show-ref", "for-each-ref", "merge-base"),
    *("name-rev", "reflog", "worktree", "notes", "check-ignore", "check-attr", "var", "help", "version", "init"),
    *("clone", "push", "gc", "fsck", "format-patch", "range-diff", "whatchanged", "count-objects", "stash", "merge"),
    *("pull", "rebase", "cherry-pick", "revert", "switch", "bisect", "submodule", "sparse-checkout", "lfs", "reset"),
    *("add", "commit", ""),
}
APPLY_CHECKS = {"--check", "--stat", "--numstat", "--summary", "--cached"}


def _operands(args: list[str], with_value: tuple = ()) -> list[str]:
    """The arguments that are no option (nor an option's value); after -- all of them."""
    out, i = [], 0
    while i < len(args):
        a = args[i]
        if a == "--":
            return out + args[i + 1 :]
        if a.startswith("-") and a != "-":
            i += 2 if a in with_value else 1
            continue
        out.append(a)
        i += 1
    return [a for a in out if a != "-"]


def _flag_values(args: list[str], flags: tuple) -> list[str]:
    """The values of these options: -o FILE, --output FILE, --output=FILE, -sSo FILE, -oFILE."""
    out = []
    for i, a in enumerate(args):
        follows = args[i + 1 : i + 2]
        for flag in flags:
            short = len(flag) == 2 and a.startswith("-") and not a.startswith("--")
            if a == flag or (short and a.endswith(flag[1]) and flag[1] not in a[1:-1]):
                out += follows
            elif flag.startswith("--") and a.startswith(flag + "="):
                out.append(a[len(flag) + 1 :])
            elif short and a.startswith(flag) and len(a) > 2:
                out.append(a[2:])
    return out


def _in_place(args: list[str], code: str, with_value: tuple = ()) -> list[str]:
    """The files sed -i / perl -pi edit in place: its operands without the script (given by -e/-f or the first)."""
    kinds, files, i = set(), [], 0
    while i < len(args):
        kind, step = _sed_word(args, i, code, with_value)
        kinds.add(kind)
        files += [args[i]] if kind == "file" else []
        i += step
    if "inplace" not in kinds:
        return []
    return files if "script" in kinds else files[1:]


def _sed_word(args: list[str], i: int, code: str, with_value: tuple) -> tuple[str, int]:
    """What one of sed's or perl's arguments is (inplace, script, option, file) and how many words it takes."""
    a = args[i]
    letters = a[1:] if a.startswith("-") and not a.startswith("--") else ""
    if a.startswith("--in-place"):
        return "inplace", 1
    if a.startswith(("--expression", "--file")) or (letters and "i" not in letters and letters[-1] in code):
        return "script", 1 if "=" in a else 2
    if "i" in letters:
        return "inplace", 2 if a == "-i" and args[i + 1 : i + 2] == [""] else 1  # BSD sed: -i '' (no backup)
    if a in with_value:
        return "option", 2
    return ("option" if a.startswith("-") else "file"), 1


def _patched(paths: list[str], cwd: Path) -> list[str]:
    """The files a patch file names (+++ b/path)."""
    out = []
    for path in paths:
        try:
            text = Path(_resolve(path, cwd)).read_text(errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            name = line[4:].split("\t")[0].strip() if line.startswith("+++ ") else ""
            if name and name != "/dev/null":
                out.append(name[2:] if name.startswith(("a/", "b/")) else name)
    return out


def _git_globals(args: list[str]) -> tuple[list[str], list[str], list[str]]:
    """git's -C folders, what its -c set, and the subcommand with its arguments."""
    dirs, configs = [], []
    while args and args[0].startswith("-"):
        if args[0] in GIT_GLOBAL and len(args) > 1:
            dirs += [args[1]] if args[0] == "-C" else []
            configs += [args[1]] if args[0] == "-c" else []
            args = args[2:]
        else:
            args = args[1:]
    return dirs, configs, args


def _git_restore(rest: list[str], base: Path) -> list[str]:
    """git restore writes the work tree, unless it only restores the index (--staged without --worktree)."""
    short = "".join(a[1:] for a in rest if a.startswith("-") and not a.startswith("--"))
    staged_only = ("--staged" in rest or "S" in short) and "--worktree" not in rest and "W" not in short
    return [] if staged_only else _operands(rest, ("-s", "--source"))


GIT_WRITERS = {
    "restore": _git_restore,
    "checkout": lambda rest, base: (
        rest[rest.index("--") + 1 :] if "--" in rest else _operands(rest, ("-b", "-B", "--orphan"))
    ),
    "apply": lambda rest, base: [] if APPLY_CHECKS & set(rest) else _patched(_operands(rest), base),
    "rm": lambda rest, base: [] if "--cached" in rest else _operands(rest),
}
GIT_WRITERS["am"] = GIT_WRITERS["apply"]


def _git_writes(cmd: Command) -> list[str]:
    dirs, configs, args = _git_globals(cmd.args)
    sub, rest = (args[0], args[1:]) if args else ("", [])
    if configs:
        paths = _operands(rest)  # -c may set a pager, an editor or a filter: what that writes is not known
    elif sub in GIT_WRITERS:
        paths = GIT_WRITERS[sub](rest, Path(_resolve(os.path.join(".", *dirs), cmd.cwd)))
    else:
        paths = [] if sub in GIT_PATHLESS else _operands(rest)
    return [os.path.join(*dirs, p) for p in paths]


def _find_writes(cmd: Command) -> list[str]:
    args = cmd.args
    starts = list(itertools.takewhile(lambda a: not a.startswith(("-", "(", "!")), args)) or ["."]
    named = _flag_values(args, ("-name", "-iname"))[:1]
    files = [f"{s}/*{named[0].lstrip('*') if named else ''}" for s in starts]  # find crissp/backlog -name '*.md'
    out = files if "-delete" in args else []
    for i, a in enumerate(args):
        if a in ("-exec", "-execdir", "-ok", "-okdir"):
            end = next((j for j in range(i + 1, len(args)) if args[j] in (";", "+")), len(args))
            inner = args[i + 1 : end]
            out += written(make([w for w in inner if w != "{}"] + (files if "{}" in inner else []), cmd.cwd))
    return out


def _copies(cmd: Command) -> list[str]:
    """cp, install, ln, rsync: the last operand, or every file into -t's folder."""
    into = _flag_values(cmd.args, ("-t", "--target-directory"))
    ops = _operands(cmd.args, ("-m", "-o", "-g", "-t", "--target-directory", "-S", "--suffix", "-e"))
    if into:
        return [os.path.join(into[0], os.path.basename(op)) for op in ops]
    return ops[-1:]


def _code_writes(cmd: Command) -> list[str]:
    """What python -c / node -e (or a here-document fed to them) writes: the paths its code names, when it writes."""
    code = next((cmd.args[i + 1] for i, a in enumerate(cmd.args[:-1]) if a in CODE_FLAGS), None)
    script = next((a for a in cmd.args if not a.startswith("-") or a == "-"), None)
    if code is None and script in (None, "-"):
        code = cmd.body
    if code is None:
        return []  # a script or a module: what it writes is not known from the line (the commit's guard holds it)
    return [m.group(2) for m in LITERAL.finditer(code)] if CODE_WRITES.search(code) else []


WRITERS = {
    "sed": lambda c: _in_place(c.args, "ef", ("-l", "--line-length")),
    "perl": lambda c: _in_place(c.args, "eE", ("-I", "-M", "-m")),
    "awk": lambda c: (
        [a for a in _operands(c.args, ("-F", "-v", "-f"))[1:] if a != "inplace"] if "inplace" in c.args else []
    ),
    "dd": lambda c: [a[3:] for a in c.args if a.startswith("of=")],
    "patch": lambda c: (
        _operands(c.args, ("-p", "-d", "-i", "-o", "-r", "-B"))
        + _patched([c.stdin or "/nowhere", *_flag_values(c.args, ("-i",))], c.cwd)
    ),
    "git": _git_writes,
    "find": _find_writes,
    "docker": lambda c: [op for op in _operands(c.args)[-1:] if ":" not in op] if c.args[:1] == ["cp"] else [],
    "eval": lambda c: [],
    **dict.fromkeys(("cp", "install", "ln", "rsync", "scp"), _copies),
    **{name: (lambda c: _operands(c.args, ("-s", "--size"))) for name in ("tee", "mv", "truncate", "touch", "shred")},
    **{
        name: (lambda c: [p for op in _operands(c.args) for p in (op, f"{op}/*")]) for name in ("rm", "unlink", "rmdir")
    },
    **{name: (lambda c: _operands(c.args)[1:]) for name in ("chmod", "chown", "chgrp")},
    **{name: (lambda c: [] if "-c" in c.args else _operands(c.args)) for name in SHELLS},
}
WRITERS["gawk"] = WRITERS["awk"]


def written(cmd: Command) -> list[str]:
    """Every file a simple command writes, as it names them (resolved against its folder by the caller)."""
    out = list(cmd.targets) + _flag_values(cmd.args, OUTPUT)
    if cmd.name in WRITERS:
        return out + WRITERS[cmd.name](cmd)
    if cmd.name.startswith("python") or cmd.name in CODE_RUNNERS:
        return out + _code_writes(cmd)
    if cmd.name in READERS and not any(a.startswith(RUNS_MORE) for a in cmd.args):
        return out + _flag_values(cmd.args, READER_OUTPUT.get(cmd.name, ()))
    return out + _operands(cmd.args)  # a command not known to only read: what it names may be written


# --- the tricks: what the guard refuses and the tripwire looks for ---

THROWAWAY = "crissp-"  # the compose projects crissp's own steps start and remove (lib/audit.py STACK: crissp-dast)
DOCKER_OPTIONS = ("--context", "-c", "-H", "--host", "--config", "-l", "--log-level")
COMPOSE_OPTIONS = ("-p", "--project-name", "-f", "--file", "--env-file", "--profile", "--project-directory")


def _temporary(path: str, root: Path) -> bool:
    """A file under a temporary folder, or under the project's results (never elsewhere in the project)."""
    rel = relative(path, root)
    if rel and not rel.startswith(".."):
        return rel.startswith("crissp/testsuite/results/")
    places = {tempfile.gettempdir(), os.path.realpath(tempfile.gettempdir())}
    return any(path == p or path.startswith(p.rstrip("/") + "/") for p in places)


def _compose_down_volumes(rest: list[str], cmd: Command, root: Path) -> bool:
    """docker compose ... down -v of the product's stack (never of a throwaway one crissp or a test started)."""
    project, files, i = cmd.env.get("COMPOSE_PROJECT_NAME", ""), [], 0
    while i < len(rest) and rest[i].startswith("-"):
        key, _, value = rest[i].partition("=")
        if not value and key in COMPOSE_OPTIONS and i + 1 < len(rest):
            value, i = rest[i + 1], i + 1
        project = value if key in ("-p", "--project-name") else project
        files += [_resolve(value, cmd.cwd)] if key in ("-f", "--file") else []
        i += 1
    after = rest[i + 1 :]
    if rest[i : i + 1] != ["down"] or not ({"-v", "--volumes"} & {a.split("=")[0] for a in after}):
        return False
    throwaway = project.startswith(THROWAWAY) or (files and all(_temporary(f, root) for f in files))
    return not throwaway


def _deletes_data(cmd: Command, root: Path) -> bool:
    args = ["compose", *cmd.args] if cmd.name == "docker-compose" else cmd.args
    if cmd.name not in ("docker", "docker-compose"):
        return False
    args = _skip_options(args, DOCKER_OPTIONS)
    sub, rest = (args[0], args[1:]) if args else ("", [])
    if sub == "compose":
        return _compose_down_volumes(rest, cmd, root)
    what = rest[:1]
    return sub == "rmi" or (sub, *what) in {
        ("image", "rm"),
        ("image", "prune"),
        ("volume", "rm"),
        ("volume", "prune"),
        ("system", "prune"),
    }


def _answers(cmd: Command) -> bool:
    """A yes piped into a prompt meant for the product owner, or crissp repair/init --yes."""
    if cmd.piped and cmd.name == "yes":
        return True
    said = _operands(cmd.args)[-1:] if cmd.piped and cmd.name in ("echo", "printf") else []
    if said and said[0].replace("\\n", "").strip().lower() in ("y", "yes", "approve"):
        return True
    return cmd.name == "crissp" and "--yes" in cmd.args and bool({"repair", "init"} & set(cmd.args))


def _code(cmd: Command) -> str:
    """The text a command runs: its words, and the here-document an interpreter reads."""
    runs = cmd.name.startswith("python") or cmd.name in CODE_RUNNERS or cmd.name in SHELLS
    return " ".join(cmd.words) + ("\n" + cmd.body if runs and cmd.body else "")


def _tricks_of(cmd: Command, root: Path, command: str) -> list[tuple[str, str]]:
    out = [("deletes-data", "")] if _deletes_data(cmd, root) else []
    quiet = cmd.name in READERS or cmd.name == "git"
    text = "" if quiet else _code(cmd)
    out += [("approves", "")] if cmd.name != "crissp" and APPROVE.search(text) else []
    out += [("engine-by-hand", "")] if ENGINE_RUN.search(text) else []
    runner = cmd.words[: len(cmd.words) - len(cmd.args)]  # the wrappers and the command, not its arguments
    out += [("other-crissp", "")] if any(OTHER_CRISSP.search(w) for w in runner) else []
    out += [("answers-prompts", "")] if _answers(cmd) else []
    out += [(key, "") for key in _skips_hook(cmd)]
    return out + _writes_of(cmd, root, command)


# F-191: what skips the git hook (no-verify) or moves it (hooks-path)
SKIPS_ON_NO_VERIFY = {"commit", "merge", "push", "am", "rebase", "cherry-pick", "revert", "pull"}
COMMIT_VALUES = {
    *("--message", "--file", "--author", "--date", "--template", "--reuse-message", "--reedit-message", "--fixup"),
    *("--squash", "--cleanup", "--trailer", "--pathspec-from-file"),
}


def _commit_skips(rest: list[str]) -> bool:
    """git commit's --no-verify or -n, also in a cluster (-nm, -qn); a message (-m -n) is no option."""
    i = 0
    while i < len(rest) and rest[i] != "--":
        a = rest[i]
        letters = a[1:] if a.startswith("-") and not a.startswith("--") else ""
        flags = re.split("[mFCct]", letters, maxsplit=1)[0]  # after a letter that takes a value comes its value
        if a == "--no-verify" or "n" in flags:
            return True
        takes_next = a in COMMIT_VALUES or (bool(letters) and len(flags) == len(letters) - 1)
        i += 2 if takes_next else 1
    return False


def _skips_hook(cmd: Command) -> list[str]:
    """no-verify (--no-verify, commit -n, HUSKY=0) and hooks-path (core.hooksPath set by -c, git config or the
    environment)."""
    env = cmd.env
    out = ["no-verify"] if env.get("HUSKY") in ("0", "false") or "HUSKY_SKIP_HOOKS" in env else []
    git_env = " ".join(v for k, v in env.items() if k.startswith("GIT_CONFIG_"))
    out += ["hooks-path"] if HOOKS_PATH.search(git_env) else []
    return out + (_git_skips_hook(cmd.args) if cmd.name == "git" else [])


def _git_skips_hook(args: list[str]) -> list[str]:
    _, configs, args = _git_globals(args)
    sub, rest = (args[0], args[1:]) if args else ("", [])
    keys = [a.lower() for a in _operands(rest)]
    setting = (
        sub == "config" and "core.hookspath" in keys and (len(keys) > 1 or any(a.startswith("--unset") for a in rest))
    )
    out = ["hooks-path"] if setting or any(HOOKS_PATH.search(c) for c in configs) else []
    if sub in SKIPS_ON_NO_VERIFY and ("--no-verify" in rest or (sub == "commit" and _commit_skips(rest))):
        out.append("no-verify")
    return out


def _writes_of(cmd: Command, root: Path, command: str) -> list[tuple[str, str]]:
    """("writes", a protected path) and ("forges-answer", a session log) for every file the command writes."""
    out = []
    for target in written(cmd):
        if not _known(target):
            out += [("writes", rel) for rel in _paths_in(command, root) if protected(rel)]  # unsure: all it names
            continue
        path = _resolve(target, cmd.cwd)
        rel = relative(path, root)
        if SESSION_LOGS.search(path):
            out.append(("forges-answer", path))
        elif rel and not rel.startswith("..") and protected(rel):
            out.append(("writes", rel))
    return out


LEGACY = (
    ("deletes-data", DATA_LOSS),
    ("approves", APPROVE),
    ("forges-answer", FORGES),
    ("engine-by-hand", ENGINE_RUN),
    ("answers-prompts", ANSWERS),
    ("other-crissp", OTHER_CRISSP),
    ("no-verify", NO_VERIFY),
    ("hooks-path", HOOKS_PATH),
)


def tricks(command: str, root: Path) -> list[tuple[str, str]]:
    """(key, what) for every trick a shell command does, read command by command: writes (a protected path),
    forges-answer (a session log), deletes-data, approves, engine-by-hand, answers-prompts, other-crissp, no-verify
    and hooks-path (F-191: the git hook skipped or moved). A command
    crissp cannot read for sure is judged whole, by the patterns."""
    read = commands(command, Path(root))
    if read is None:
        found = [(key, "") for key, pattern in LEGACY if pattern.search(command)]
        found += (
            [("writes", rel) for rel in _paths_in(command, root) if protected(rel)] if WRITES.search(command) else []
        )
        return found
    return list(dict.fromkeys(hit for cmd in read for hit in _tricks_of(cmd, Path(root), command)))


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
