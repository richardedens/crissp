"""The building practices, put in front of the agent when it starts to write (E11-F4-03), not only refused after.

    crissp practices --claude <event>     Claude Code's hooks (.claude/settings.json): session_start, prompt, post_tool,
                                          stop
    crissp practices --vibe <event>       Mistral Vibe's hooks (.vibe/hooks.toml): session_start, pre_agent, post_tool,
                                          post_agent

The hook's payload comes on stdin, as the agent sends it; the answer goes to stdout in the agent's own format (nothing:
nothing to add). What it adds:
- session_start: the short card (the limits from lib/limits.py, design first, test first, never silenced);
- the prompt (Claude Code) or pre_agent (Vibe): the card and a request for the PBI's shape, only when the prompt picks up
  work (a PBI id, "crissp: help me with build"); any other prompt costs nothing; E12-F1-02: the rules of the
  engineering standard the PBI names in its Standards line, within STANDARDS_BUDGET (lib/standards.py);
- post_tool: the crissp item tool moving a PBI to doing gets the same; the first file of a kind in a session (Python,
  React, script, CSS) gets that kind's card and the scores of the file's functions over the limits; once per kind per
  session (crissp/testsuite/results/practices/<session>.json);
- stop (Claude Code) or post_agent (Vibe), E11-F4-05: a function the turn made new over the limits, or grew, sends the
  turn back with the refusal and how to split it (decision block, Vibe's deny: a retry); once, never for old debt.
A project adds its own practices to a card in crissp/practices/<kind>.md; crissp's own are never removed. Everything
crissp cannot read is left to the agent: exit 0, nothing said.
"""

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gatekeep
import guards
import limits
import project
import quality
import standards
import touch

BUDGET = 1600  # what one answer may add to the agent's context, in characters
CARDS = {
    "python": (
        "Python, by layer: a route reads the request and calls one service; a service runs one use case; the domain "
        "is pure logic without I/O, tested without stand-ins; a repository alone talks to the database. Guard "
        "clauses, a table instead of an if/elif chain, a typed object (dataclass, NamedTuple) past 4 parameters."
    ),
    "react": (
        "React: one component, one job, at most 150 lines; state next to where it is used; a render function inside a "
        "component becomes a component; logic and effects in a custom hook, one concern each; data through an API "
        "client, never fetch in a component; JSX at most 6 deep; measure before memo."
    ),
    "script": (
        "TypeScript and JavaScript: small pure functions, one job each; a lookup table instead of a switch or an "
        "if/else chain; no nested ternary; at most 3 nested callbacks; I/O at the edges."
    ),
    "css": (
        "CSS: classes only, never an id; at most 3 rules deep, 4 compound selectors and specificity 0,4,0; one "
        "component's styles together."
    ),
}
KINDS = {".py": "python", ".tsx": "react", ".jsx": "react", ".ts": "script", ".js": "script", ".mjs": "script"}
KINDS |= {".css": "css"}
PBI = re.compile(r"\bE\d+-F\d+-\d+\b", re.IGNORECASE)
STANDARDS_BUDGET = 2400  # E12-F1-02: what the standards of the PBI picked up may add, in characters
PICKUP = re.compile(r"\bE\d+-F\d+-\d+\b|crissp: help me with build", re.IGNORECASE)
ITEM_TOOL = re.compile(r"crissp\w*[._]item$")
SHAPE = "Before the first line, name the PBI's shape (stage build says how) and show it."
SPLIT = "Over the limits already: touched means simpler; take one job out, pinned by a test first."


def card(root: Path) -> str:
    """The short card: the limits (the project's own if stricter) and how to stay within them."""
    return f"C.R.I.S.S.P. building practices (crissp/CRISSP.md, Readable code). {limits.readable_code()}"


def held(root: Path) -> dict:
    """The project's limits: crissp's, or its stricter ones (suites.json complexity); crissp's when it cannot tell."""
    try:
        return project.load(root)["complexity"]["limits"]
    except (project.ConfigError, ValueError):
        return limits.CRISSP


def kind_card(root: Path, kind: str) -> str:
    own = root / "crissp" / "practices" / f"{kind}.md"
    extra = own.read_text(encoding="utf-8").strip() if own.is_file() else ""
    return CARDS[kind] + (f"\nThis project: {extra}" if extra else "")


def scores(root: Path, rel: str, lizard) -> list[str]:
    """The file's functions over the limits, worst first, at most five; none when lizard cannot run."""
    path = root / rel
    if not path.is_file():
        return []
    try:
        return touch.over_limits(rel, path.read_text(encoding="utf-8", errors="replace"), held(root), lizard)[:5]
    except quality.QualityError:
        return []


def seen(root: Path, session: str, kind: str) -> bool:
    """Whether the session had this kind's card already; marks it as had."""
    path = project.results(root) / "practices" / f"{re.sub(r'[^\w.-]', '_', session or 'none')}.json"
    had = json.loads(path.read_text()) if path.is_file() else []
    if kind in had:
        return True
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([*had, kind]))
    return False


def relative(root: Path, tool_input) -> str | None:
    """The project path of the file a tool call names, or None."""
    name = tool_input.get("file_path") or tool_input.get("path") if isinstance(tool_input, dict) else None
    if not name:
        return None
    path = Path(name) if Path(name).is_absolute() else root / name
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return None


def start(payload: dict, root: Path, lizard) -> tuple[str, str] | None:
    return "context", card(root)


def item_standards(root: Path, prompt: str) -> str:
    """E12-F1-02 (D-08): the rules of the standard the PBI in the prompt names, within their budget, and the crissp
    tool's call for the rest; nothing when it names none."""
    named = PBI.search(prompt)
    refs = standards.of_item(root, named.group(0)) if named else None
    found = standards.select(standards.rules(root), refs)[0] if refs else []
    if not found:
        return ""
    item_id = named.group(0).upper()
    text, rest = standards.within(found, STANDARDS_BUDGET)
    more = f"\n{rest} more: the crissp tool standards with item {item_id}." if rest else ""
    return f"\nThe standards {item_id} names:\n{text}{more}"


def pickup(payload: dict, root: Path, lizard) -> tuple[str, str] | None:
    prompt = str(payload.get("prompt") or "")
    if not PICKUP.search(prompt):
        return None
    return "context", f"{card(root)}\n{SHAPE}{item_standards(root, prompt)}"


def first_of_kind(payload: dict, root: Path, lizard) -> tuple[str, str] | None:
    """The item tool moving a PBI to doing: the card; else the first file of its kind: its card and scores."""
    args = payload.get("tool_input")
    if ITEM_TOOL.search(str(payload.get("tool_name") or "")):
        return (
            pickup({"prompt": str(args.get("id") or "E0-F0-00")}, root, lizard)
            if args.get("status") == "doing"
            else None
        )
    rel = relative(root, args)
    kind = KINDS.get(Path(rel).suffix) if rel else None
    if kind is None or seen(root, str(payload.get("session_id") or ""), kind):
        return None
    found = scores(root, rel, lizard)
    return "context", "\n".join([kind_card(root, kind), *found, *([SPLIT] if found else [])])[:BUDGET]


def turn(payload: dict, root: Path, lizard) -> tuple[str, str] | None:
    """E11-F4-05: the end of a turn (Claude Code's Stop, Vibe's post_agent): the per-function judgement (lib/touch.py)
    on what is not committed yet; a new or grown knot sends the turn back, once (then the commit hook holds the line)."""
    if payload.get("stop_hook_active"):
        return None
    refused = touch.check(root, gatekeep.working(root), lizard)
    return ("refuse", "\n".join(refused)) if refused else None


def before_after(root: Path, rel: str, args: dict) -> tuple[bytes | None, bytes]:
    """What a write or an edit replaces, and what it puts there (an edit: its strings; a write: the whole file)."""
    if "content" in args:
        path = root / rel
        return (path.read_bytes() if path.is_file() else None), str(args["content"]).encode()
    edits = [e for e in args.get("edits") or [args] if isinstance(e, dict)]
    old, new = ("".join(str(e.get(k) or "") for e in edits).encode() for k in ("old_string", "new_string"))
    return old, new


def suppression(payload: dict, root: Path, lizard) -> tuple[str, str] | None:
    """E11-F4-04 (E11-F3-01): a write or an edit that adds a suppression comment to code is denied before it lands
    (prose may name one; crissp's own checkout is held by its review)."""
    args = payload.get("tool_input")
    rel = relative(root, args)
    if rel is None or Path(rel).suffix in gatekeep.PROSE or guards.is_engine(root):
        return None
    added = gatekeep.added_suppressions(*before_after(root, rel, args))
    if not added:
        return None
    return "deny", (
        f"{rel} adds {', '.join(added)}: crissp's tools ignore a suppression and the commit hook refuses it "
        "(crissp/CRISSP.md, Readable code: never silenced). Change the code so the rule holds."
    )


HANDLERS = {
    "session_start": start,
    "prompt": pickup,
    "pre_agent": pickup,
    "post_tool": first_of_kind,
    "stop": turn,
    "post_agent": turn,
    "pre_tool": suppression,
}
AGENTS = ("--claude", "--vibe")


def say(agent: str, payload: dict, found: tuple[str, str]) -> dict:
    """The answer in the agent's own format."""
    kind, text = found
    if agent == "--vibe" and kind != "context":
        return {"decision": "deny", "reason": text}
    if kind == "refuse":
        return {"decision": "block", "reason": text}
    if kind == "deny":
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": text,
            }
        }
    if agent == "--vibe":
        return {"hook_specific_output": {"additional_context": text}}
    return {
        "hookSpecificOutput": {"hookEventName": str(payload.get("hook_event_name") or ""), "additionalContext": text}
    }


def root_of(payload: dict, env: dict) -> Path:
    """The project: the payload's folder or the nearest one above it with crissp/ in it, else CRISSP_ROOT."""
    here = Path(str(payload.get("cwd") or env.get("CRISSP_ROOT") or os.getcwd())).resolve()
    found = next((p for p in (here, *here.parents) if (p / "crissp").is_dir()), None)
    return found or Path(env.get("CRISSP_ROOT") or here).resolve()


def main(argv: list[str], env: dict, *, stdin=None, out=None, lizard=None) -> int:
    out = out or sys.stdout
    if len(argv) != 2 or argv[0] not in AGENTS or argv[1] not in HANDLERS:
        out.write(f"usage: crissp practices {'|'.join(AGENTS)} {'|'.join(HANDLERS)}\n")
        return 2
    try:
        payload = json.loads((stdin or sys.stdin).read() or "{}")
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    found = HANDLERS[argv[1]](payload, root_of(payload, env), lizard)
    if found:
        out.write(json.dumps(say(argv[0], payload, found)) + "\n")
    return 0


# --- the hooks, written by crissp init and crissp repair --yes next to crissp's guard ---

CLAUDE_EVENTS = {
    "SessionStart": ("session_start", None),
    "UserPromptSubmit": ("prompt", None),
    "PostToolUse": ("post_tool", "Read|Write|Edit|MultiEdit|mcp__crissp__item"),
    "PreToolUse": ("pre_tool", "Write|Edit|MultiEdit"),
    "Stop": ("stop", None),
    "SubagentStop": ("stop", None),
}


def line_for(guard_line: str, agent: str, event: str) -> str:
    """The shell line of a practices hook: the guard's own crissp, as the project starts it."""
    return f"{guard_line.removesuffix(' guard')} practices --{agent} {event}"


def _is_practices(entry) -> bool:
    return isinstance(entry, dict) and any(
        isinstance(h, dict) and " practices --" in str(h.get("command", "")) for h in entry.get("hooks") or []
    )


def claude_settings(data: dict, guard_line: str) -> dict:
    """.claude/settings.json with crissp's guard (guards.py) and the practices hooks; the project's own stay, crissp's
    are replaced, never doubled."""
    out = guards.claude_settings(data, guard_line)
    hooks = dict(out["hooks"])
    for name, (event, matcher) in CLAUDE_EVENTS.items():
        entry = {"hooks": [{"type": "command", "command": line_for(guard_line, "claude", event), "timeout": 60}]}
        mine = [h for h in hooks.get(name) or [] if not _is_practices(h)]
        hooks[name] = [*mine, {**({"matcher": matcher} if matcher else {}), **entry}]
    return {**out, "hooks": hooks}


VIBE_EVENTS = (  # (event, match, strict): Vibe accepts strict only for pre_tool, post_tool and pre_agent
    ("session_start", None, False),
    ("pre_agent", "main", False),
    ("post_tool", r"re:(file_system\.)?(read_file|write_file|edit)|.*crissp\w*[._]item", False),
    ("post_agent", "main", False),
    ("pre_tool", r"re:(file_system\.)?(write_file|edit)", True),
)


def vibe_hooks(guard_line: str) -> str:
    """.vibe/hooks.toml: crissp's guard (guards.py) and the practices, one entry per event."""
    entries = [
        f'\n[[hooks]]\nname = "crissp-practices-{event}"\ntype = "{event}"\n'
        + (f"match = {json.dumps(match)}\n" if match else "")
        + ("strict = true\n" if strict else "")
        + f"timeout = 60\ncommand = {json.dumps(line_for(guard_line, 'vibe', event))}\n"
        for event, match, strict in VIBE_EVENTS
    ]
    head = "\n# E11-F4-03..05: the building practices when work starts, the judgement at the end of each turn\n"
    return guards.vibe_hooks(guard_line) + head + "".join(entries)
