"""The one pin (F-170): the crissp a project runs is the `crissp==<version>` in its .mcp.json, and nothing else.

Every other place that names a crissp (.vibe/config.toml, the git hook, a deploy script, the README, the agreement) is
a copy that `crissp repair --yes` keeps level with it, or reads it (the hook). The crissp command, the hook, the MCP
server and the dashboard compare the crissp that runs with the pin, and with the newest on PyPI, and say it loudly
when they differ: an older crissp quietly running a project is what this module is for.

    project_pin(root)        the version .mcp.json pins, or None (no pin: crissp's own checkout, or not brought in)
    order(version)           a version as something to compare (PEP 440's release, pre, post, dev and local), or None
    public(version)          a version without its local label: 0.2.5+devos.1 is a local build of 0.2.5
    local_build(running, root)  "a local build (0.2.5+devos.1) of the pinned 0.2.5", or None
    latest(env)              the newest crissp on PyPI: asked at most once a day (a cache under ~/.cache/crissp),
                             never with CRISSP_OFFLINE, and None when PyPI does not answer
    pins(root)               every crissp version each agent's settings file names (SETTINGS: .mcp.json, .vibe, .claude,
                             .codex)
    disagreement(root)       when those pins disagree: each file with its pin, and the repair to run; else None
    warnings(running, ...)   what to say when the crissp that runs is not the pinned one, or not the newest
    restart(running, root)   the MCP server's answer when the project moved its pin after the server started
    strays(root, version)    every other crissp version a tracked file names, outside the history (the CI guard)
    others(env, running)     every other `crissp` command on PATH and the version it is (crissp version lists them)

The one upgrade, for every project: `uvx crissp@latest repair --yes`. Standard library only.
"""

import json
import os
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

MCP = ".mcp.json"
UPGRADE = "uvx crissp@latest repair --yes"
PYPI = "https://pypi.org/pypi/crissp/json"
DAY = 24 * 3600  # seconds the newest version on PyPI is remembered
TIMEOUT = 3  # seconds PyPI may take; it is asked at most once a day
LOCAL = r"\+[a-z0-9]+(?:\.[a-z0-9]+)*"  # PEP 440's local version label: 0.2.5+devos.1, a build of 0.2.5 of one's own
RELEASE = re.compile(r"(\d+(?:\.\d+)*)(?:\.?(a|b|rc)(\d*))?(?:\.?post(\d*))?(?:\.?dev(\d*))?(" + LOCAL + ")?")
UNKNOWN = "0+unknown"  # the package's own version when it is not installed: no version (src/crissp/__init__.py)
PRE = {"a": 0, "b": 1, "rc": 2}
# a crissp version as the files name it: crissp==X.Y.Z, crissp@X.Y.Z, crissp X.Y.Z, crissp vX.Y.Z, C.R.I.S.S.P. X.Y.Z
NAMED = re.compile(
    r"(?i:\b(?:crissp|C\.R\.I\.S\.S\.P\.))(?:==|@| v?)(\d+\.\d+(?:\.\d+)*(?:\.?(?:a|b|rc|dev|post)\d*)*"
    r"(?:" + LOCAL + r")?)(?![\w.]*\d)"
)
UNPINNED = re.compile(r"\buvx crissp (?=[a-z-]+\b)")  # uvx, crissp, a command: what uvx cached, never the newest
# F-202: the settings that start the pinned crissp (the agents' MCP servers and hooks), tracked or written per machine
SETTINGS = (
    MCP,
    ".vibe/config.toml",
    ".vibe/hooks.toml",
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".codex/*.toml",
    ".codex/*.json",
)
PINNED = re.compile(r"crissp(?:==|@)(\d+(?:\.\d+)*(?:\.?(?:a|b|rc|dev|post)\d*)*(?:" + LOCAL + r")?)")
HISTORY = ("CHANGELOG.md", "crissp/backlog/", "crissp/testsuite/changes.json")
FIXTURES = ("crissp/testsuite/tests/", "crissp/testsuite/package_tests/", "crissp/uxsuite/tests/")
BIG = 1_000_000  # bytes: a file this large is no script, settings file or text


def order(version: str | None) -> tuple | None:
    """A version as a tuple that compares the way PEP 440 orders them (1.0.dev1 < 1.0a1 < 1.0rc1 < 1.0 < 1.0.post1);
    None for what is no version (0+unknown, a word). A local version (0.2.5+devos.1) comes after its public one, its
    segments compared as PEP 440 does: a number after a word (F-197)."""
    m = None if version == UNKNOWN else RELEASE.fullmatch(str(version or ""))
    if m is None:
        return None
    release, pre, pre_n, post, dev, local = m.groups()
    numbers = tuple(int(x) for x in release.split("."))
    numbers += (0,) * (6 - len(numbers))
    final = (-1, 0) if dev is not None and post is None else (3, 0)  # 1.0.dev1 comes before 1.0a1
    rank = (PRE[pre], int(pre_n or 0)) if pre else final
    return (
        numbers,
        rank,
        -1 if post is None else int(post or 0),
        (1, 0) if dev is None else (0, int(dev or 0)),
        local_order(local),
    )


def local_order(local: str | None) -> tuple:
    """A local version label (+devos.1) as PEP 440 compares it: segment by segment, a number after a word; none first."""
    return tuple((1, int(x), "") if x.isdigit() else (0, 0, x) for x in (local or "").lstrip("+").split(".") if x)


def public(version: str | None) -> str | None:
    """The version without its local label: what a pin without a label is met by (0.2.5+devos.1 is a build of 0.2.5)."""
    return None if version is None else version.partition("+")[0]


def against(running: str, pinned: str) -> tuple | None:
    """The running crissp's order as the pin sees it: a pin without a local label is met by any local build of it."""
    return order(running if "+" in pinned else public(running))


def local_build(running: str, root: Path) -> str | None:
    """F-197: a local build of the pinned crissp, said plainly (it is no newer crissp than the pin)."""
    pinned = project_pin(root)
    if pinned is None or "+" in pinned or "+" not in running or order(running) is None:
        return None
    return f"a local build ({running}) of the pinned {pinned}" if order(public(running)) == order(pinned) else None


def project_pin(root: Path) -> str | None:
    """The version the project pins: the crissp==<version> argument of the crissp server in its .mcp.json."""
    try:
        data = json.loads((Path(root) / MCP).read_text())
    except (OSError, ValueError):
        return None
    server = ((data if isinstance(data, dict) else {}).get("mcpServers") or {}).get("crissp")
    args = server.get("args") if isinstance(server, dict) else None
    pins = [a for a in args if isinstance(a, str) and a.startswith("crissp==")] if isinstance(args, list) else []
    return pins[0].removeprefix("crissp==") if pins else None


def cache_file(env: dict) -> Path:
    base = env.get("XDG_CACHE_HOME") or str(Path(env.get("HOME") or Path.home()) / ".cache")
    return Path(base) / "crissp" / "latest.json"


def ask_pypi(url: str) -> str:
    """The newest version PyPI's JSON API names. Only https, or this machine (a test's stand-in)."""
    where = urllib.parse.urlsplit(url)
    if where.scheme != "https" and where.hostname != "127.0.0.1":
        raise ValueError(f"not asked: {url} is not https")
    with urllib.request.urlopen(url, timeout=TIMEOUT) as answer:  # noqa: S310 - https, or 127.0.0.1 (see above)
        return str(json.loads(answer.read(1_000_000))["info"]["version"])


def latest(env: dict, now=time.time, fetch=ask_pypi) -> str | None:
    """The newest crissp on PyPI, remembered for a day; the remembered one (or None) when PyPI does not answer."""
    if env.get("CRISSP_OFFLINE"):
        return None
    path = cache_file(env)
    try:
        cached = json.loads(path.read_text())
        version, at = str(cached["version"]), float(cached.get("at", 0))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        version, at = None, 0.0
    if version and 0 <= now() - at < DAY:
        return version
    try:
        found = fetch(env.get("CRISSP_PYPI_URL") or PYPI)
    except (OSError, ValueError, KeyError, TypeError):
        return version
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"version": found, "at": now()}) + "\n")
    except OSError:
        pass  # a cache that cannot be written: asked again next time
    return found


def warnings(running: str, root: Path, newest: str | None = None) -> list[str]:
    """What to say, loudly, when the crissp that runs is older or newer than the project's pin, or older than the
    newest on PyPI. Nothing for a version that is no version (a checkout never installed)."""
    now = order(running)
    if now is None:
        return []
    out = []
    pin = project_pin(root)
    if order(pin) is not None and order(pin) != against(running, pin):
        older = against(running, pin) < order(pin)
        out.append(
            f"crissp {running} is running, but this project pins crissp=={pin} ({MCP}): "
            + (
                f"an older crissp than the project's. Run `{UPGRADE}` (or `uvx crissp=={pin} <command>`); a `crissp` "
                "installed with uv tool or pipx stays at its version: `crissp version` names every one on PATH."
                if older
                else f"a newer crissp than the pin. Run `{UPGRADE}`: it moves the pin and every copy of it."
            )
        )
    if order(newest) is not None and order(public(running)) < order(newest):
        out.append(
            f"crissp {newest} is the newest on PyPI; this is {running}. Run `{UPGRADE}`. A bare `uvx crissp` keeps "
            "running the crissp uvx cached first; `uvx crissp@latest` asks PyPI (and `uvx --refresh crissp@latest` "
            "right after a release)."
        )
    said = disagreement(root)
    return out + ([said] if said else [])


def loud(lines: list[str]) -> str:
    """The warnings as a block nobody reads past."""
    return "".join(f"!! crissp: {line}\n" for line in lines)


def restart(running: str | None, root: Path) -> str | None:
    """F-170: the MCP server is started once per session; when the project's pin moved after it started (an upgrade),
    every answer says so instead of quietly running the older crissp."""
    pin = project_pin(root)
    if order(running) is None or order(pin) is None or order(pin) == against(running, pin):
        return None
    return (
        f"crissp was {'upgraded' if order(pin) > against(running, pin) else 'moved back'} to {pin} ({MCP}), but these crissp "
        f"tools are still {running}, started before that. Restart them, then ask again: in Claude Code /mcp, then "
        "crissp, Reconnect (or start a new session); in Mistral Vibe, restart Vibe. Nothing was done with the older "
        "crissp." + (f" Also {said}" if (said := disagreement(root)) else "")
    )


def pins(root: Path) -> dict[str, list[str]]:
    """F-202: every crissp version each agent's settings file names (SETTINGS), by its path in the project."""
    root = Path(root)
    found = {}
    for path in sorted({p for glob in SETTINGS for p in root.glob(glob) if p.is_file()}):
        named = sorted({m.group(1) for m in PINNED.finditer(text_of(path) or "")}, key=lambda v: order(v) or ())
        if named:
            found[path.relative_to(root).as_posix()] = named
    return found


def disagreement(root: Path) -> str | None:
    """F-202: when the pins disagree, each file with its pin and the repair that moves them all to the newest."""
    found = pins(root)
    every = {v for named in found.values() for v in named}
    if len(every) < 2:
        return None
    newest = max(every, key=lambda v: order(v) or ())
    listed = ", ".join(f"{rel}: {' '.join(named)}" for rel, named in found.items())
    return f"the crissp pins disagree: {listed}. Run `uvx crissp@{newest} repair --yes`: it moves every pin to that crissp."


def tracked(root: Path) -> list[str]:
    """The files git tracks in the project; none without git."""
    try:
        done = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=False)
    except OSError:
        return []
    return sorted(p for p in done.stdout.decode(errors="replace").split("\0") if p) if done.returncode == 0 else []


def text_of(path: Path) -> str | None:
    """A small text file's text; None for a large, binary or unreadable one."""
    try:
        if not path.is_file() or path.stat().st_size > BIG:
            return None
        return path.read_bytes().decode()
    except (OSError, UnicodeDecodeError):
        return None


def strays(root: Path, version: str, files: list[str] | None = None) -> list[str]:
    """Every crissp version other than version a tracked file names, and every unpinned `uvx crissp <command>`, as
    "file:line: what"; the history (CHANGELOG.md, the backlog, changes.json) and the tests' fixtures are left out."""
    out = []
    for rel in tracked(root) if files is None else files:
        if rel.startswith(HISTORY + FIXTURES) or rel.endswith(("package-lock.json", ".lock")):
            continue
        for number, line in enumerate((text_of(Path(root) / rel) or "").splitlines(), 1):
            named = sorted({m.group(1) for m in NAMED.finditer(line) if m.group(1) != version})
            out += [f"{rel}:{number}: crissp {v}, not {version}" for v in named]
            if UNPINNED.search(line):
                out.append(f"{rel}:{number}: an unpinned `uvx crissp <command>` (uvx runs what it cached)")
    return out


def others(env: dict, running: str, run=subprocess.run) -> list[tuple[str, str]]:
    """Every `crissp` command on PATH that is another version than the one running: (where, what it says)."""
    seen, out = set(), []
    for folder in (env.get("PATH") or "").split(os.pathsep):
        path = Path(folder or ".") / "crissp"
        if not folder or not os.access(path, os.X_OK) or path.is_dir() or path.resolve() in seen:
            continue
        seen.add(path.resolve())
        try:
            said = run([str(path), "--version"], capture_output=True, text=True, timeout=10, check=False).stdout
        except (OSError, subprocess.SubprocessError):
            said = ""
        said = said.strip() or "no answer to --version"
        if said != f"crissp {running}":
            out.append((str(path), said))
    return out


def report(running: str, where: str, root: Path, env: dict, *, newest: str | None, run=subprocess.run) -> str:
    """crissp version: which crissp runs and from where, the project's pin, the newest on PyPI, every other crissp on
    PATH, and what to do about any of them."""
    pin = project_pin(root)
    lines = [
        f"crissp {running} (running: {where})",
        f"project pin: crissp=={pin} in {Path(root) / MCP}" if pin else f"project pin: none in {Path(root) / MCP}",
        f"newest on PyPI: {newest}" if newest else "newest on PyPI: not asked (CRISSP_OFFLINE) or not reached",
    ]
    for path, said in others(env, running, run):
        lines.append(
            f"another crissp on PATH: {path} says {said!r}: `uv tool upgrade crissp` (or pipx upgrade crissp) "
            "brings it level, `uv tool uninstall crissp` removes it"
        )
    built = local_build(running, root)
    lines += [f"this is {built}"] if built else []
    lines += [f"!! {line}" for line in warnings(running, root, newest)]
    lines.append(f"The one upgrade, in every project: {UPGRADE} (moves the pin and every copy of it).")
    return "\n".join(lines)
