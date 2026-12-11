"""Put back in place what a project has out of place (F-10, D-02): `crissp repair` says it, `crissp repair --yes` does it.

    python3 crissp/testsuite/lib/repair.py [--yes]

The project is CRISSP_ROOT, or the current directory. What it puts in place:

    steps      suites.json still holds the old template's steps on src/ (and src/ is not there), or no steps at all:
               the default parts' steps from the template (app/backend, app/frontend; each exists once its part does).
               The project's own path rules and shared ground stay; the template's shared ground is added
    suites     suites.json has steps of its own but lacks steps, path rules, shared ground or the audit block the
               template has (F-160): each step whose part is here is added with its path rules; one whose part is not
               here is said (lib/level.py)
    new-steps  suites.json is the project's own but lacks a step a newer template has (quality, licenses, dast; F-145):
               the template's step and its audit settings are added, and quality on a path rule that runs sast;
               the project's own steps, rules and settings stay
    ux-url     the UX suite walks the old template's 127.0.0.1:5173 while app/frontend has no Vite dev server: the local
               stack's address (deploy.json compose.url with its default port, else 127.0.0.1:8080)
    ux-extra   anything in crissp/uxsuite/ that is not its configuration (a prototype, notes): moved to docs/ux/<name>.
               The product lives in app/; a design is `crissp ux --propose <walk>`
    agreement  crissp/CLAUDE.md says the tools come from `crissp/tool`, which an installed project does not have: the
               crissp MCP server, registered in .mcp.json
    missing    a file of the template's crissp/ folder is not there (the uxsuite's .gitignore, a backlog skeleton, the
               testsuite's changes.json …): made from the template, filled in as crissp init does; first-visit.json
               only while the project has no walks of its own
    crissp-md  crissp/CRISSP.md is not this crissp's: replaced by it (it is the framework's text, never a project's own)
    agents     the crissp skill (.agents/skills/crissp/SKILL.md) is not there or not this crissp's (F-111), the root
               AGENTS.md is the old pointer crissp wrote, or crissp/AGENTS.md has the old intro (F-110): this crissp's
    gitignore  .gitignore lacks some of the framework's rules (secrets, dumps, results): added, nothing removed
    sessions   crissp/CLAUDE.md's "Sessions that stay small" is not this crissp's (F-21): the section is crissp's own,
               so it is replaced by the template's, or added before "Working with the product owner" (else at the end)
    stages     crissp/CLAUDE.md's "The six stages" is not this crissp's (F-130: a session says the stage the work is in
               and offers help with it): replaced by the template's, or added before "Sessions that stay small"
               (else before "Working with the product owner", else at the end)
    vibe-pin   .vibe/config.toml pins an older crissp than the one that repairs (F-27): the pin moves, as in .mcp.json
    pins       a tracked file still pins an older crissp==<version> (F-161: a deploy script, a README, the agreement,
               deploy settings, their tests): each moves to the crissp that repairs and is listed; the history
               (CHANGELOG.md, crissp/backlog/, changes.json) stays as it was
    git-hook   .githooks/pre-commit is not there or differs from crissp's (F-205: an older crissp's), or core.hooksPath
               is not set (F-50): the template's hook, and
               core.hooksPath .githooks, so git runs the lint steps before every commit; never over a core.hooksPath
               or .git/hooks of the project's own (said instead). The framework's own checkout: only turned on
    vibe       .vibe/config.toml is not there, does not name this folder (F-100: cwd and CRISSP_ROOT, which Vibe's
               desktop app needs; only a config that holds crissp's server alone is written anew), or the project is
               not trusted in Vibe's trusted_folders.toml
               (F-24; VIBE_HOME, else ~/.vibe): the config is made from the template with this crissp's pin, and the
               folder is added to the trusted list (never removed; a folder marked untrusted, or a file crissp does
               not know, is left as it is: lib/vibe.py); with no Vibe home only the config is made

And what needs a person, said but not done: not brought in (no crissp/: crissp init); no commit yet; no
docker-compose.yml (nothing runs for the UX suite to walk);
a move whose place is taken; a template step whose part is not here; a scan of the project's own that a crissp step
already runs (F-162: bandit, gitleaks, Grype), with the one to keep. It never deletes, never overwrites what a project
wrote (only the spots named above), never changes the backlog's content and never commits. The framework's own
repository is left as it is, but for its git hook and its .vibe/config.toml.
Exit 0: nothing left to say, or --yes put it in place; 1: something is out of place or needs you; 2: wrong arguments.
"""

import datetime
import os
import re
import shutil
import sys
from pathlib import Path

import gatekeep  # F-176: what repair writes into the gates is crissp's own
import guards  # F-171 to F-175: crissp's own files, the one Python, the images, the agents' guard
import hook  # F-50: the lint before every commit, shared with crissp init
import level  # F-160 to F-162: the template's steps, every stale pin, scans the project runs itself
import lint_start  # F-155: the lint baseline of every frontend_lint step, shared with crissp lint
import pin  # F-170: the one pin; a pin only moves up
import upgrade  # F-145: the steps a newer crissp brings, shared with crissp init
import vibe  # F-26: Vibe's trusted folders, shared with crissp init
from repair_agents import SKILL, fix_agents, fix_guard, fix_pin, fix_vibe, fix_vibe_pin, vibe_needs
from repair_git import committed, fix_hook
from repair_kit import ENGINE, SUITES, TEMPLATE, Repair, brought_in, is_engine, python_of, read, write

TEAM = Path("crissp/uxsuite/team.json")
CHANGES = Path("crissp/testsuite/changes.json")
DEPLOY = "crissp/deploy/deploy.json"
CHART = "crissp/deploy/helm/app/"  # crissp's chart; a product's own is elsewhere, named by deploy.json cluster.chart
OLD_URL = "http://127.0.0.1:5173"
OLD_KEYS = {"unit", "lint"}
RENAMED = {"unit": "backend", "lint": "backend-lint"}  # a project's own path rule follows its step to the new name
OLD_PATHS = {"src/", "tests/"}
UX_CONFIG = {
    "team.json",
    "walks",
    "personas",
    "rules",
    "PRINCIPLES.md",
    "README.md",
    ".gitignore",
    "results",
    ".DS_Store",
    "__pycache__",
}
SKIP = {"__pycache__", ".DS_Store", "results"}
FIRST_WALK = Path("uxsuite/walks/first-visit.json")
SESSIONS = "## Sessions that stay small"
STAGES = "## The six stages"
BEFORE = "## Working with the product owner"
OLD_TOOL = re.compile(r"`crissp/tool`,(\s+)registered(\s+)in `\.mcp\.json`")


def stack_url(root: Path) -> str:
    compose = (read(root / "crissp/deploy/deploy.json") or {}).get("compose") or {}
    port = (compose.get("port") or {}).get("default", 8080)
    return str(compose.get("url", "http://127.0.0.1:{port}")).replace("{port}", str(port))


def fix_steps(root: Path) -> Repair | None:
    data = read(root / SUITES)
    steps = data.get("steps", []) if data is not None else None
    if not isinstance(steps, list) or not all(isinstance(s, dict) for s in steps):
        return None
    if steps and not ({s.get("key") for s in steps} <= OLD_KEYS and not (root / "src").exists()):
        return None
    template = read(TEMPLATE / SUITES)

    def do() -> None:
        own = [
            {**r, "steps": [RENAMED.get(k, k) for k in r.get("steps", [])]}
            for r in data.get("paths", [])
            if r.get("match") not in OLD_PATHS
        ]
        shared = data.get("shared", [])
        data["steps"] = template["steps"]
        data["paths"] = template["paths"] + own
        data["shared"] = shared + [r for r in template["shared"] if r["match"] not in {s.get("match") for s in shared}]
        data.setdefault("audit", template["audit"])  # F-160: what the template's audit step scans
        upgrade.add(data, template)  # F-145: with the audit settings of the newer steps
        write(root / SUITES, data)

    why = "no steps" if not steps else "the old template's steps on src/, which is not there"
    return Repair("steps", f"{SUITES}: {why} → the default parts' steps (app/backend, app/frontend)", do)


def fix_new_steps(root: Path) -> Repair | None:
    """F-145: the template's newer steps (quality, licenses, dast) and their audit settings, where the steps are the
    project's own (an empty or old list gets the template's whole list from `steps`)."""
    data = read(root / SUITES)
    steps = data.get("steps") if data is not None else None
    if is_engine(root) or not isinstance(steps, list) or not steps or fix_steps(root):
        return None
    template = read(TEMPLATE / SUITES)
    gap = upgrade.missing(data, template)
    if not gap["steps"] and not gap["audit"] and not gap["rules"]:
        return None

    def do() -> None:
        now = read(root / SUITES)  # read again: the suites repair may have added the template's other steps first
        upgrade.add(now, template)
        write(root / SUITES, now)

    return Repair("new-steps", f"{SUITES}: {upgrade.said(gap)}", do)


def fix_ux_url(root: Path) -> Repair | None:
    team = read(root / TEAM)
    if team is None or team.get("url") != OLD_URL or list((root / "app/frontend").glob("vite.config.*")):
        return None
    url = stack_url(root)

    def do() -> None:
        team["url"] = url
        write(root / TEAM, team)

    return Repair("ux-url", f"{TEAM}: {OLD_URL} → {url}, the local stack (app/frontend has no Vite dev server)", do)


def extras(root: Path) -> list[Path]:
    ux = root / "crissp/uxsuite"
    if is_engine(root) or not ux.is_dir():
        return []
    return sorted(p for p in ux.iterdir() if p.name not in UX_CONFIG)


def fix_ux_extra(root: Path) -> Repair | None:
    moves = [p for p in extras(root) if not (root / "docs/ux" / p.name).exists()]
    if not moves:
        return None

    def do() -> None:
        (root / "docs/ux").mkdir(parents=True, exist_ok=True)
        for p in moves:
            shutil.move(str(p), str(root / "docs/ux" / p.name))

    said = ", ".join(f"{p.relative_to(root)} → docs/ux/{p.name}" for p in moves)
    return Repair(
        "ux-extra",
        f"not the UX suite's configuration: {said} (the product lives in app/; a design is crissp ux --propose)",
        do,
        moves,
    )


def fix_agreement(root: Path) -> Repair | None:
    path = root / "crissp/CLAUDE.md"
    text = path.read_text() if path.is_file() else ""
    if (root / "crissp/tool").is_dir() or not OLD_TOOL.search(text):
        return None

    def do() -> None:
        path.write_text(OLD_TOOL.sub(r"the crissp MCP server,\1registered\2in `.mcp.json`", text))

    return Repair(
        "agreement",
        "crissp/CLAUDE.md: the tools come from `crissp/tool`, which is not here → the crissp MCP server in .mcp.json",
        do,
    )


def fix_missing(root: Path) -> Repair | None:
    if not brought_in(root):
        return None
    walks = list((root / "crissp/uxsuite/walks").glob("*.json"))
    values = {
        "PRODUCT": (read(root / SUITES) or {}).get("product") or root.name,
        "OWNER": "the product owner",
        "DATE": datetime.date.today().isoformat(),
        "PYTHON": python_of(root),
    }
    missing = [
        (src, rel)
        for src in sorted((TEMPLATE / "crissp").rglob("*"))
        if src.is_file() and not SKIP & set(src.parts)
        for rel in [src.relative_to(TEMPLATE / "crissp")]
        if not (root / "crissp" / rel).exists() and not (rel == FIRST_WALK and walks)
    ]
    if not missing:
        return None

    def do() -> None:
        for src, rel in missing:
            text = src.read_text()
            for key, value in values.items():
                text = text.replace("{{" + key + "}}", value)
            (root / "crissp" / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / "crissp" / rel).write_text(text)

    said = ", ".join(f"crissp/{rel}" for _, rel in missing)
    return Repair("missing", f"not there: {said} → made from the template (as crissp init does)", do)


def fix_crissp_md(root: Path) -> Repair | None:
    if not brought_in(root):
        return None
    target, framework = root / "crissp/CRISSP.md", (ENGINE / "CRISSP.md").read_text()
    if target.is_file() and target.read_text() == framework:
        return None
    return Repair(
        "crissp-md",
        "crissp/CRISSP.md is not this crissp's framework text → this crissp's",
        lambda: target.write_text(framework),
    )


def span(text: str, heading: str) -> tuple[int, int] | None:
    """Where the section under heading lies: from its heading up to the next one (or the end); None when absent."""
    m = re.search(rf"^{re.escape(heading)}$", text, re.MULTILINE)
    if not m:
        return None
    nxt = re.search(r"^## ", text[m.end() :], re.MULTILINE)
    return m.start(), m.end() + nxt.start() if nxt else len(text)


def section(text: str, heading: str) -> str:
    """The section under heading, ending in one blank line; '' when it is not there."""
    where = span(text, heading)
    return text[where[0] : where[1]].rstrip("\n") + "\n\n" if where else ""


def fix_section(root: Path, key: str, heading: str, before: tuple[str, ...]) -> Repair | None:
    """A section of the agreement that is crissp's own: this crissp's text, in place of an old one, or added before the
    first of the headings in before that is there (else at the end)."""
    path = root / "crissp/CLAUDE.md"
    if not brought_in(root) or not path.is_file():
        return None
    ours = section((TEMPLATE / "crissp/CLAUDE.md").read_text(), heading)
    have = section(path.read_text(), heading)
    if have == ours:
        return None

    def do() -> None:
        text = path.read_text()  # read again: the agreement repair may have changed it first
        old = span(text, heading)
        where = old or next((w for h in before if (w := span(text, h))), None)
        if where:
            end = where[1] if old else where[0]
            text = text[: where[0]] + ours + text[end:]
        else:
            text = text.rstrip("\n") + "\n\n" + ours
        path.write_text(text)

    return Repair(key, f'crissp/CLAUDE.md: "{heading[3:]}" is {"old" if have else "missing"} → this crissp\'s', do)


def fix_sessions(root: Path) -> Repair | None:
    """F-21: the agreement's sessions section is crissp's."""
    return fix_section(root, "sessions", SESSIONS, (BEFORE,))


def fix_stages(root: Path) -> Repair | None:
    """F-130: the agreement's six stages are crissp's: what a session says and offers on a <!-- CRISSP --> prompt."""
    return fix_section(root, "stages", STAGES, (SESSIONS, BEFORE))


def fix_gitignore(root: Path) -> Repair | None:
    if not brought_in(root):
        return None
    path = root / ".gitignore"
    have = set(path.read_text().splitlines()) if path.is_file() else set()
    rules = [x for x in (TEMPLATE / "gitignore.crissp").read_text().splitlines() if x and not x.startswith("#")]
    missing = [x for x in rules if x not in have]
    if not missing:
        return None

    def do() -> None:
        text = path.read_text() if path.is_file() else ""
        path.write_text(
            text
            + ("\n" if text and not text.endswith("\n") else "")
            + "# --- C.R.I.S.S.P.: added by crissp repair\n"
            + "\n".join(missing)
            + "\n"
        )

    return Repair(
        "gitignore",
        f".gitignore lacks {len(missing)} of the framework's rules ({', '.join(missing[:3])}"
        f"{' …' if len(missing) > 3 else ''}) → added",
        do,
    )


def fix_changes(root: Path) -> Repair | None:
    """F-20: the dashboard reads a change's source as {file, symbol}; a plain path becomes the file from the top."""
    path = root / CHANGES
    data = read(path)
    entries = data.get("changes") if data else None
    if not isinstance(entries, list):
        return None
    plain = sum(isinstance(src, str) for c in entries if isinstance(c, dict) for src in c.get("sources", []))
    if not plain:
        return None

    def do() -> None:
        for c in entries:
            if isinstance(c, dict):
                c["sources"] = [
                    {"file": src, "symbol": ""} if isinstance(src, str) else src for src in c.get("sources", [])
                ]
        write(path, data)

    return Repair(
        "changes",
        f"{CHANGES}: {plain} sources are plain paths → {{file, symbol}} (the file from the top; "
        "name a symbol to show the fix itself)",
        do,
    )


def older(root: Path, version: str | None) -> list[str]:
    """F-170: the crissp that repairs is older than the project's pin: said, and nothing is moved back."""
    have = pin.project_pin(root)
    if pin.order(version) is None or pin.order(have) is None or pin.order(version) >= pin.order(have):
        return []
    return [
        f"this crissp ({version}) is older than the project's pin crissp=={have} ({pin.MCP}): nothing was moved "
        f"back. Run `{pin.UPGRADE}` (a bare `uvx crissp` runs what uvx cached; `crissp version` names every crissp on "
        "PATH)"
    ]


RESTART = (
    "The pin moved: restart the crissp tools of every open session, they still run the older crissp. Claude Code: "
    "/mcp, then crissp, Reconnect (or a new session); Mistral Vibe: restart Vibe. A running dashboard restarts itself "
    "on its next `crissp dashboard`."
)
MOVES = ("mcp-pin", "vibe-pin", "pins")  # the repairs that move a pin


def fix_suites(root: Path) -> Repair | None:
    """F-160: suites.json lacks steps (whose part is here), path rules, shared ground or the audit block the template
    has. A project with no steps or the old template's steps gets the whole default from fix_steps instead."""
    data = read(root / SUITES)
    steps = data.get("steps") if brought_in(root) and data is not None else None
    if not isinstance(steps, list) or not steps or not all(isinstance(s, dict) for s in steps):
        return None
    if {s.get("key") for s in steps} <= OLD_KEYS and not (root / "src").exists():
        return None
    out, what, _ = level.suites(root, data, read(TEMPLATE / SUITES))
    if out is None:
        return None
    return Repair("suites", f"{SUITES} lacks {'; '.join(what)} → added", lambda: write(root / SUITES, out))


def suites_needs(root: Path) -> list[str]:
    """F-160: a template step whose part is not here: said, for the folder the project keeps that part in."""
    data = read(root / SUITES)
    if not brought_in(root) or data is None or fix_steps(root) or not isinstance(data.get("steps"), list):
        return []
    return level.suites(root, data, read(TEMPLATE / SUITES))[2]


def fix_pins(root: Path, version: str | None) -> Repair | None:
    """F-161: every tracked file that still pins an older crissp (a deploy script, a README, the agreement, deploy
    settings, their tests) moves to the crissp that repairs, so the release gate runs the crissp the session runs."""
    found = level.stale_pins(root, version) if version and brought_in(root) else {}
    if not found:
        return None
    said = ", ".join(f"{rel} ({' '.join(old)})" for rel, old in found.items())
    return Repair(
        "pins",
        f"older crissp pins in {said} → crissp=={version}, the crissp that repairs",
        lambda: level.move_pins(root, found, version),
    )


def find(root: Path, version: str | None = None, home: Path | None = None) -> list[Repair]:
    """What is out of place, in the order it is put in place."""
    return [
        r
        for r in (
            fix_steps(root),
            fix_suites(root),
            fix_new_steps(root),
            fix_ux_url(root),
            fix_ux_extra(root),
            fix_agreement(root),
            fix_sessions(root),
            fix_stages(root),
            fix_missing(root),
            fix_crissp_md(root),
            fix_agents(root),
            fix_gitignore(root),
            fix_changes(root),
            fix_pin(root, version),
            fix_vibe_pin(root, version),
            fix_pins(root, version),
            fix_vibe(root, version, home),
            fix_hook(root),
            fix_engine(root),
            fix_image_policy(root),
            fix_guard(root, version),
            fix_lint_baseline(root),
        )
        if r
    ]


def drifted(root: Path) -> list[str]:
    """guards.drift, without what crissp-md, agents and git-hook put back; "<file> (changed|added)" each."""
    own = ("crissp/CRISSP.md", ".githooks/pre-commit", SKILL)  # git-hook puts the hook back (F-205)
    return [f for f in guards.drift(root, ENGINE) if not f.startswith(own)] if brought_in(root) else []


def fix_engine(root: Path) -> Repair | None:
    """F-171: a crissp-owned file a hand (an agent) changed: crissp's own copy back. F-199: never the chart's
    templates: a chart that differs from crissp's is the product's (chart_needs says so), never overwritten or moved."""
    # an added file (one crissp has not) is never moved: only the chart's folder has those
    found = [f for f in drifted(root) if not f.startswith(CHART) and f.endswith(" (changed)")]
    if not found:
        return None
    theirs = dict(guards.owned(root, ENGINE))

    def do() -> None:
        for rel in (f.removesuffix(" (changed)") for f in found):
            shutil.copyfile(theirs[rel], root / rel)
            shutil.copymode(theirs[rel], root / rel)

    return Repair(
        "engine",
        f"crissp's own files changed by hand: {', '.join(found)} → crissp's own again (the product's settings go in "
        "deploy.json, values.yaml and suites.json)",
        do,
    )


def deployed_chart(root: Path) -> str:
    """deploy.json's cluster.chart, as a project path (crissp's chart when it names none)."""
    data = read(root / DEPLOY) or {}
    cluster = data.get("cluster") if isinstance(data.get("cluster"), dict) else {}
    chart = str(cluster.get("chart") or "").strip().removeprefix("./").rstrip("/")
    return chart or CHART.removesuffix("/")


def chart_needs(root: Path) -> list[str]:
    """F-199: crissp's chart with templates that are not crissp's: the product's work, said and left alone. A chart
    deploy.json's cluster.chart does not deploy is not looked at."""
    if deployed_chart(root) != CHART.removesuffix("/"):
        return []
    found = [f for f in drifted(root) if f.startswith(CHART)]
    if not found:
        return []
    return [
        f"{CHART}templates differ from crissp's chart: {', '.join(found)}; crissp repair leaves them. Settings go in "
        f"{CHART}values.yaml and {DEPLOY}; a chart of the product's own goes in its own folder (e.g. "
        "deploy/helm/<product>) with cluster.chart in deploy.json pointing at it, and crissp's templates back"
    ]


def fix_image_policy(root: Path) -> Repair | None:
    """F-172: suites.json's audit has no image_policy: the template's (dhi.io first, then the official images, every
    image pinned by digest). From then on the hook and the audit refuse a floating tag."""
    data = read(root / SUITES)
    audit = data.get("audit") if isinstance(data, dict) else None
    if not brought_in(root) or not isinstance(audit, dict) or "image_policy" in audit:
        return None
    policy = read(TEMPLATE / SUITES)["audit"]["image_policy"]

    def do() -> None:
        audit["image_policy"] = policy
        write(root / SUITES, data)

    return Repair(
        "images",
        f"{SUITES} has no audit.image_policy → {', '.join(policy['registries'])}, every image pinned by digest "
        "(the commit and the audit refuse a floating tag from then on; the crissp tool images gives the one to use)",
        do,
    )


def python_needs(root: Path) -> list[str]:
    """F-173: a project that names no Python: said, with the one to set."""
    data = read(root / SUITES)
    if not brought_in(root) or data is None or guards.python(root):
        return []
    have = str((data.get("audit") or {}).get("python") or guards.PYTHON)
    return [
        f'{SUITES} names no Python: set "python": "{have}" (or the one the product runs), and every Dockerfile, '
        "requires-python, ruff target-version and .python-version follow it"
    ]


def needs(root: Path) -> list[str]:
    """What a person has to do: said, never done."""
    out = [
        f"docs/ux/{p.name} is already there: {p.relative_to(root)} stays; move it by hand"
        for p in extras(root)
        if (root / "docs/ux" / p.name).exists()
    ]
    if not (root / "crissp").is_dir():
        out.append("not brought in: no crissp/ here; crissp init brings it in")
    if hook.needs(root):
        out.append(hook.needs(root))
    out += vibe_needs(root)
    out += suites_needs(root)
    out += python_needs(root)
    if brought_in(root):
        out += level.overlaps(root)  # F-162
    out += chart_needs(root)  # F-199
    if not committed(root):
        out.append("no commit yet: the checks test what is committed; review the diff and commit")
    if not is_engine(root) and not (root / "docker-compose.yml").exists():
        out.append(
            "no docker-compose.yml: nothing runs for the UX suite to walk; build app/backend, app/frontend and "
            "the stack first (not a prototype in crissp/uxsuite/)"
        )
    return out


def fix_lint_baseline(root: Path) -> Repair | None:
    """F-155: a frontend_lint step without a lint baseline: written from what the lint finds now, so a project that
    already has code is green at once and its findings only go down. main() writes it after the other repairs, so a
    frontend-lint step fix_suites just added gets one too."""
    if not brought_in(root) or is_engine(root):
        return None
    found = {  # E11-F1-06: a baseline from before the rules a newer crissp brings takes them in, once
        "no lint baseline for {} → written from what the lint finds now": lint_start.pending(root),
        "the rules a newer crissp brings are not in the lint baseline of {} → taken in once": lint_start.untaken(root),
    }
    said = "; ".join(text.format(", ".join(keys)) for text, keys in found.items() if keys)
    if not said:
        return None
    return Repair("lint-base", f"{said} (commit {lint_start.lint_ratchet.BASELINE})", lambda: None)


def write_lint_baselines(root: Path, env: dict, lint) -> None:
    """F-155: after the other repairs, so a frontend-lint step a repair just added gets its baseline too."""
    if fix_lint_baseline(root):
        lint(root, env)


def main(argv: list[str], env: dict, lint=lint_start.start) -> int:
    if argv not in ([], ["--yes"]):
        print("usage: crissp repair [--yes]")
        return 2
    root = Path(env.get("CRISSP_ROOT") or os.getcwd()).resolve()
    version = env.get("CRISSP_VERSION")
    fixes, yes = find(root, version, vibe.home(env)), argv == ["--yes"]
    print(f"crissp repair: {len(fixes)} out of place." if fixes else "crissp repair: nothing out of place.")
    # crissp's own checkout is held by its review, not by approvals
    before = gatekeep.gate_files(root) if yes and brought_in(root) else None
    for r in fixes:
        print(f"  {r.key:<10} {r.what}")
        if yes:
            r.do()
    if yes:
        write_lint_baselines(root, env, lint)
    if before is not None:
        gatekeep.vouch(root, before, f"crissp repair {version or ''}".strip())  # F-176: its own writes are crissp's
    left = older(root, version) + needs(root)
    say_after(fixes, yes, left)
    return 0 if yes or not (fixes or left) else 1


def say_after(fixes: list[Repair], yes: bool, left: list[str]) -> None:
    """What needs the product owner, what was done, and (F-170) to restart the sessions when a pin moved."""
    if left:
        print("Needs you:")
        for line in left:
            print(f"  - {line}")
    if fixes and yes:
        print(f"Repaired {len(fixes)}. Review the diff and commit when you are happy.")
        if any(r.key in MOVES for r in fixes):
            print(RESTART)
    elif fixes:
        print("crissp repair --yes puts them in place. Nothing is committed.")


if __name__ == "__main__":  # pragma: no cover — run by the crissp command (crissp repair); main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
