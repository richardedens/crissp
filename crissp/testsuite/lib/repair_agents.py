"""What crissp repair (lib/repair.py) puts in place for the agents: the files crissp wrote for them (the crissp skill,
AGENTS.md; F-110, F-111), the crissp pin their MCP tools start (.mcp.json, .vibe/config.toml; F-20, F-27, F-170),
Vibe's config and trust (F-24, F-100) and the agents' guard (.vibe/hooks.toml, .claude/settings.json; F-175).
Standard library only; it never imports repair.py.
"""

import json
import re
import tomllib
from pathlib import Path

import guards  # F-175: the agents' guard command
import pin  # F-170: the one pin; a pin only moves up
import practices  # E11-F4-03: the practices hooks next to the agents' guard
import vibe  # F-26: Vibe's trusted folders, shared with crissp init
from repair_git import git_ok
from repair_kit import TEMPLATE, Repair, brought_in, is_engine, python_of, read, write

SKILL = ".agents/skills/crissp/SKILL.md"  # F-111: the playbook for the crissp tools, an agent skill (Vibe loads it)
# F-110: the texts crissp wrote before the root AGENTS.md gave the first moves: crissp's own, so they are replaced
OLD_AGENTS = re.compile(
    r"# (.+) — for agents\n\nRead `crissp/AGENTS\.md` \(what an agent next to the main session must "
    r"know\) and `crissp/CLAUDE\.md` \(the agreement\)\.\n"
)
OLD_INTRO = (
    "The agreement is **crissp/CLAUDE.md**: read it first, it applies to every agent. This file only adds what is "
    "specific to\nworking as an agent next to the main session.\n"
)


def fix_agents(root: Path) -> Repair | None:
    """F-110/F-111: the agent files crissp wrote (the crissp skill, the root AGENTS.md's first moves, crissp/AGENTS.md
    saying it is not for the main session) are this crissp's; a file the project wrote itself is left as it is."""
    if not brought_in(root):
        return None
    skill, playbook = root / SKILL, (TEMPLATE / "agents/skills/crissp/SKILL.md").read_text()
    top, sub = root / "AGENTS.md", root / "crissp/AGENTS.md"
    old_top = OLD_AGENTS.fullmatch(top.read_text()) if top.is_file() else None
    sub_text = sub.read_text() if sub.is_file() else ""
    new_intro = (TEMPLATE / "crissp/AGENTS.md").read_text().split("\n\n")[1] + "\n"
    writes = {}
    if not skill.is_file() or skill.read_text() != playbook:
        writes[SKILL] = (skill, playbook)
    if old_top:
        writes["AGENTS.md"] = (
            top,
            (TEMPLATE / "AGENTS.md")
            .read_text()
            .replace("{{PRODUCT}}", old_top.group(1))
            .replace("{{PYTHON}}", python_of(root)),
        )
    if OLD_INTRO in sub_text:
        writes["crissp/AGENTS.md"] = (sub, sub_text.replace(OLD_INTRO, new_intro))
    if not writes:
        return None

    def do() -> None:
        for path, text in writes.values():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    return Repair(
        "agents",
        f"{', '.join(writes)}: not this crissp's (the first moves for an agent, the crissp skill) → this crissp's",
        do,
    )


def up(old: str, version: str) -> bool:
    """F-170: a pin moves up only, to the crissp that repairs: an older crissp never moves a project back. A pin that
    is no version (a word, a typo) moves to it too."""
    now, was = pin.order(version), pin.order(old.removeprefix("crissp=="))
    return now is not None and (was is None or was < now)


def newest(version: str | None, have: str | None) -> str | None:
    """F-170: the newer of the crissp that repairs and the project's pin (a config written anew never pins lower)."""
    if pin.order(have) is not None and (pin.order(version) is None or pin.order(have) > pin.order(version)):
        return have
    return version


def fix_pin(root: Path, version: str | None) -> Repair | None:
    """F-20: .mcp.json pins crissp for its MCP tools; the crissp that repairs moves the pin to itself."""
    path = root / ".mcp.json"
    data = read(path)
    server = ((data or {}).get("mcpServers") or {}).get("crissp")
    args = server.get("args") if isinstance(server, dict) else None
    pins = [i for i, a in enumerate(args or []) if isinstance(a, str) and a.startswith("crissp==")]
    if not version or not pins or not up(args[pins[0]], version):
        return None
    old = args[pins[0]]

    def do() -> None:
        args[pins[0]] = f"crissp=={version}"
        write(path, data)

    return Repair("mcp-pin", f".mcp.json: {old} → crissp=={version}, the crissp that repairs (its MCP tools)", do)


def fix_vibe_pin(root: Path, version: str | None) -> Repair | None:
    """F-27: .vibe/config.toml pins crissp like .mcp.json; the crissp that repairs moves that pin to itself too. Only
    the pin's text changes (comments and other servers stay); an unknown or ambiguous config is left as it is."""
    path = root / ".vibe" / "config.toml"
    try:
        text = path.read_text() if path.is_file() else ""
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        return None
    servers = data.get("mcp_servers")
    args = (
        next((s.get("args") for s in servers if isinstance(s, dict) and s.get("name") == "crissp"), None)
        if isinstance(servers, list)
        else None
    )
    pins = [a for a in args if isinstance(a, str) and a.startswith("crissp==")] if isinstance(args, list) else []
    if not version or not pins or not up(pins[0], version) or text.count(json.dumps(pins[0])) != 1:
        return None
    old, new = pins[0], f"crissp=={version}"

    def do() -> None:
        path.write_text(text.replace(json.dumps(old), json.dumps(new)))

    return Repair("vibe-pin", f".vibe/config.toml: {old} → {new}, the same pin as .mcp.json (Vibe's MCP tools)", do)


def only_crissp(text: str) -> bool:
    """F-100: a .vibe/config.toml that holds nothing but the crissp server, as crissp wrote it: safe to write anew.
    Asked only of a config vibe.pinned could read."""
    data = tomllib.loads(text)
    servers = data.get("mcp_servers")
    return (
        set(data) == {"mcp_servers"}
        and isinstance(servers, list)
        and len(servers) == 1
        and isinstance(servers[0], dict)
        and servers[0].get("name") == "crissp"
    )


def vibe_untrusted(root: Path, home: Path | None) -> Path | None:
    """Vibe's trust file when Vibe is installed and this folder is not in it (F-26: untrusted or unknown: left alone)."""
    if home is None or not home.is_dir() or vibe.state(home, root) != "absent":
        return None
    return home / vibe.FILE


def vibe_rewrite(config: Path, root: Path) -> tuple[str | None, bool]:
    """.vibe/config.toml's text (None: not there), and whether crissp writes it: not there, or only crissp's server."""
    text = config.read_text() if config.is_file() else None
    return text, text is None or (not vibe.pinned(text, root) and only_crissp(text))


def vibe_config_said(text: str | None, command: str, args: list[str]) -> str:
    """Why .vibe/config.toml is written: it is not there, or it does not name this folder (F-100)."""
    if text is None:
        return (
            f".vibe/config.toml is not there → {Path(command).name} {' '.join(args[-2:])}, started in this "
            "folder (the server .mcp.json registers for Claude Code)"
        )
    return (
        ".vibe/config.toml does not name this folder (cwd, CRISSP_ROOT) or this shell's PATH: Vibe's "
        "desktop app starts the server elsewhere, with its own PATH → written anew for this folder"
    )


def fix_vibe(root: Path, version: str | None, home: Path | None) -> Repair | None:
    """F-24: Vibe onboarding for a project brought in before it: .vibe/config.toml with the MCP pin, and the folder
    trusted when Vibe is installed (home None or not a folder: only the config). F-100: a config that does not name
    this folder (cwd and CRISSP_ROOT: Vibe's desktop app needs both) is written anew when it holds only crissp's
    server; the framework's own checkout gets one that starts its own server."""
    engine = is_engine(root) and (root / "crissp" / "tool" / "server.py").is_file()
    if not (engine or (brought_in(root) and version)):
        return None
    config = root / ".vibe" / "config.toml"
    text, rewrite = vibe_rewrite(config, root)
    untrusted = vibe_untrusted(root, home)
    if not rewrite and untrusted is None:
        return None
    command, args = vibe.server(root, newest(version, pin.project_pin(root)), engine)
    said = [vibe_config_said(text, command, args)] if rewrite else []
    said += [f"not trusted in {untrusted} → added (never removed)"] if untrusted else []

    def do() -> None:
        if rewrite:
            config.parent.mkdir(parents=True, exist_ok=True)
            config.write_text(vibe.config(root, command, args))
        if untrusted:
            vibe.trust(home, root)

    return Repair("vibe", "; ".join(said), do)


def vibe_needs(root: Path) -> list[str]:
    """F-100: what only a person can do for Vibe: a config with servers of its own that does not name this folder,
    and a config still in git (it names one machine's folder now)."""
    config = root / ".vibe" / "config.toml"
    if not (brought_in(root) or is_engine(root)) or not config.is_file():
        return []
    out = []
    text = config.read_text()
    if not vibe.pinned(text, root) and not only_crissp(text):
        out.append(
            f'.vibe/config.toml has servers of its own: give the crissp server cwd = "{root}" and '
            f'[mcp_servers.env] CRISSP_ROOT = "{root}" by hand, so Vibe\'s desktop app finds it'
        )
    if git_ok(root, "ls-files", "--error-unmatch", ".vibe/config.toml"):
        out.append(
            "`.vibe/config.toml` is in git, but it names this machine's folder now: git rm --cached "
            ".vibe/config.toml and commit (each clone's crissp repair --yes writes its own)"
        )
    return out


def guard_line(root: Path, version: str | None) -> str | None:
    """F-175: the command the agents' hooks run: the pinned crissp's `guard`, started as the project starts crissp."""
    want = newest(version, pin.project_pin(root))
    if pin.order(want) is None:
        return None
    return guards.guard_command(*vibe.server(root, want))


def fix_guard(root: Path, version: str | None) -> Repair | None:
    """F-175: the agents' own tools refuse what crissp owns: .vibe/hooks.toml (Vibe's pre_tool hook; per machine, not
    in git) and .claude/settings.json (Claude Code's deny rules and PreToolUse hook; the project's own settings stay)."""
    line = guard_line(root, version) if brought_in(root) else None
    if line is None:
        return None
    hooks, settings = root / ".vibe" / "hooks.toml", root / ".claude" / "settings.json"
    vibe_text = practices.vibe_hooks(line)
    have = read(settings) if settings.is_file() else {}
    claude = practices.claude_settings(have, line) if have is not None else None
    for_vibe = not hooks.is_file() or hooks.read_text() != vibe_text
    for_claude = claude is not None and claude != have
    parts = [".vibe/hooks.toml → crissp's pre_tool guard for Vibe"] * for_vibe + [
        ".claude/settings.json → crissp's deny rules and PreToolUse guard for Claude Code (yours stay)"
    ] * for_claude
    if not parts:
        return None

    def do() -> None:
        if for_vibe:
            hooks.parent.mkdir(parents=True, exist_ok=True)
            hooks.write_text(vibe_text)
        if for_claude:
            settings.parent.mkdir(parents=True, exist_ok=True)
            # read again: a fix done before this one (the pins) may have changed the file since the plan (F-201)
            write(settings, practices.claude_settings(read(settings) or have, line))

    return Repair("guard", "; ".join(parts), do)
