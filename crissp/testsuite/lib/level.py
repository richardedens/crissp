"""What crissp repair needs to bring a project level with the template (F-160 to F-162), next to repair.py.

- suites    suites.json lacks steps, path rules, shared ground or the audit block the template has (F-160; the newest
            steps quality, licenses and dast are lib/upgrade.py's, repair key new-steps): a missing
            step whose part is here is added (its path rules too); one whose part is not here is said, as is a step
            the project has under its own name (the same `run`: not missing)
- pins      tracked files, and the agents' settings (.claude, .codex: F-201, tracked or not), still name an older
            `crissp==<version>` than the crissp that repairs (F-161): deploy
            scripts, a README, the agreement, deploy settings. Each one moves to this crissp and is listed; the
            history (CHANGELOG.md, crissp/backlog/, crissp/testsuite/changes.json) is left as it was, and .mcp.json and
            .vibe/config.toml have repairs of their own
- overlaps  the project runs a scan of its own that a crissp step already runs (F-162): bandit (backend-lint runs
            ruff's S rules, the same checks), gitleaks (the secrets step scans the whole history, which a scan of the
            tree misses) or Grype (the audit step scans the same images with trivy): said, with one recommended,
            never changed

Nothing here writes: repair.py does, with --yes. Standard library only.
"""

import re
from pathlib import Path

import pin  # F-170: the one pin, and how versions compare
import upgrade  # F-145: the newest steps (quality, licenses, dast) and their settings are its to add
from pin import text_of, tracked  # the tracked files and their text, shared with the CI guard

# crissp==<version> (pip, uvx) and crissp@<version> (uvx): both pin, a local label too (F-197); crissp@latest does not
PIN = re.compile(r"crissp(==|@)(\d+(?:\.\d+)*(?:\.?(?:a|b|rc|dev|post)\d*)*(?:" + pin.LOCAL + r")?)")
HISTORY = pin.HISTORY
OWN_REPAIR = (".mcp.json", ".vibe/config.toml")  # fix_pin and fix_vibe_pin
# F-201: the agents' settings that start the pinned crissp (a hook, a server), written per machine and often not
# tracked: Claude Code's and Codex's. They move with the pin whether git tracks them or not.
MACHINE = (".claude/settings.json", ".claude/settings.local.json", ".codex/*.toml", ".codex/*.json")


def machine_files(root: Path) -> list[str]:
    """The agents' settings files this project has (MACHINE), by their path in the project."""
    return sorted({p.relative_to(root).as_posix() for glob in MACHINE for p in root.glob(glob) if p.is_file()})


# --- suites: the template's steps, path rules, shared ground and audit block ---


def _steps(root: Path, steps: list, template: dict) -> tuple[list[dict], list[str]]:
    """The template's steps the project lacks: (the ones whose part is here, what is said of the others)."""
    have, runs = {s.get("key") for s in steps}, {s.get("run") for s in steps}
    added, said = [], []
    for step in template.get("steps", []):
        if step["key"] in have or step["key"] in upgrade.NEW or step.get("run") in runs:
            continue
        part = step.get("when")
        if part is None or (root / part).exists():
            added.append(step)
        else:
            said.append(
                f"suites.json has no {step['key']} step ({step['label'].removeprefix('CRISSP: ')}): its part "
                f"{part} is not here; add one for the folder your project keeps it in (`run`: {step['run']})"
            )
    return added, said


def _paths(data: dict, template: dict, keys: set, added: set) -> list[dict]:
    """The project's path rules, with the added steps where the template's rules run them."""
    paths = [dict(r, steps=list(r.get("steps", []))) for r in data.get("paths", [])]
    for rule in template.get("paths", []):
        new = [k for k in rule["steps"] if k in added]
        own = next((r for r in paths if r.get("match") == rule["match"]), None)
        if new and own is None:
            paths.append({"match": rule["match"], "steps": [k for k in rule["steps"] if k in keys]})
        elif new:
            own["steps"] += [k for k in new if k not in own["steps"]]
    return paths


def suites(root: Path, data: dict, template: dict) -> tuple[dict | None, list[str], list[str]]:
    """(the suites.json to write, or None when nothing is added; what is added; what needs a person)."""
    steps = data.get("steps") or []
    added, said = _steps(root, steps, template)
    new = {s["key"] for s in added}
    shared = data.get("shared", [])
    more = [r for r in template.get("shared", []) if r["match"] not in {s.get("match") for s in shared}]
    audit = "audit" not in data and "audit" in template
    what = [
        *[f"the template's steps {', '.join(s['key'] for s in added)} (their parts are here)"] * bool(added),
        *["its audit block (what the audit step scans; a place that is not there is skipped)"] * audit,
        *[f"its shared ground {', '.join(r['match'] for r in more)}"] * bool(more),
    ]
    if not what:
        return None, [], said
    paths = _paths(data, template, {s.get("key") for s in steps} | new, new)
    out = {**data, "steps": steps + added, "paths": paths, "shared": shared + more}
    if audit:
        out["audit"] = template["audit"]
    return out, what, said


# --- pins: every crissp==<old> in the tracked files ---


def stale_pins(root: Path, version: str) -> dict[str, list[str]]:
    """Each tracked file, and each agent's settings file (F-201), that names an older crissp than version (outside the
    history), with the pins it names."""
    now = pin.order(version)
    if now is None:  # not a version crissp could pin
        return {}
    found = {}
    for rel in sorted({*tracked(root), *machine_files(root)}):
        if rel.startswith(HISTORY) or rel in OWN_REPAIR:
            continue
        text = text_of(root / rel)
        old = sorted({m.group(0) for m in PIN.finditer(text or "") if (pin.order(m.group(2)) or now) < now})
        if old:
            found[rel] = old
    return found


def move_pins(root: Path, found: dict[str, list[str]], version: str) -> None:
    """The older pins found move to version; nothing else in a file changes."""
    for rel, old in found.items():
        path = root / rel
        stale = set(old)
        path.write_text(
            PIN.sub(
                lambda m, stale=stale: f"crissp{m.group(1)}{version}" if m.group(0) in stale else m.group(0),
                path.read_text(),
            )
        )


# --- overlaps: a project's own scans next to crissp's ---

# where a project runs its tools: CI, pre-commit, task runners, scripts, its dependency lists
RUNS = re.compile(
    r"(^|/)(\.github/workflows/[^/]+\.ya?ml|\.gitlab-ci\.yml|\.pre-commit-config\.ya?ml|Makefile|Justfile|"
    r"Taskfile\.ya?ml|Jenkinsfile|azure-pipelines\.ya?ml|bitbucket-pipelines\.yml|tox\.ini|noxfile\.py|setup\.cfg|"
    r"pyproject\.toml|package\.json|requirements[^/]*\.txt|[^/]+\.sh|\.bandit)$"
)
BANDIT = re.compile(r"\bbandit\b")
TREE = re.compile(r"gitleaks\s+(dir\b|protect\b(?![^\n]*--staged)|detect\b[^\n]*--no-git)")
HISTORY_SCAN = re.compile(r"gitleaks/gitleaks-action|gitleaks\s+(git\b(?![^\n]*--staged)|detect\b(?![^\n]*--no-git))")
GRYPE = re.compile(r"\bgrype\b|anchore/scan-action")


SCANS = (("bandit", BANDIT), ("tree", TREE), ("history", HISTORY_SCAN), ("grype", GRYPE))
# per scan a project runs again, what crissp's step does of it and the one to keep ({files}: where the project runs it)
OVERLAP = {
    "bandit": "bandit ({files}) and crissp's backend-lint run the same checks: ruff's S rules are bandit's. "
    "Recommended: keep ruff S (one tool and one configuration, much faster) and drop bandit",
    "tree": "gitleaks on the files ({files}) and crissp's secrets step: the step scans the whole git history, which "
    "also finds a secret committed once and deleted later. Recommended: keep the secrets step and drop the scan of the "
    "files (a pre-commit `gitleaks git --staged` can stay: it stops a secret before it lands)",
    "history": "gitleaks on the history ({files}) and crissp's secrets step scan the same commits. Recommended: keep "
    "one; crissp's is pinned and reads your .gitleaks.toml and .gitleaksignore",
    "grype": "Grype ({files}) and crissp's audit step scan the same images (trivy). Recommended: keep trivy (pinned and "
    "checksum-checked, and it also checks the Dockerfiles and the chart) and drop Grype; or keep Grype and set "
    "audit.images to [] in crissp/testsuite/suites.json",
}


def scans_in(rel: str, text: str) -> list[str]:
    """The scans (SCANS) a file where a project runs its tools runs; a .bandit file is bandit's own."""
    return [name for name, pattern in SCANS if pattern.search(text) or (name == "bandit" and rel.endswith(".bandit"))]


def overlaps(root: Path) -> list[str]:
    """What the project's own scans do again of what crissp's steps do, with the one to keep."""
    hits: dict[str, list[str]] = {name: [] for name, _ in SCANS}
    for rel in tracked(root):
        if rel.startswith("crissp/") or not RUNS.search(rel):
            continue
        for name in scans_in(rel, text_of(root / rel) or ""):
            hits[name].append(rel)
    return [OVERLAP[name].format(files=", ".join(files)) for name, files in hits.items() if files]
