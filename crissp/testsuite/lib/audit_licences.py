"""Licences (lib/audit.py licenses): how free a licence is, every package of an npm lock file and of resolved
requirements with its licence (from PyPI for pip, cached), the CycloneDX SBOM of them, and the findings of a licence
a product may not ship. Standard library only."""

import datetime
import json
import re
from pathlib import Path

import tools
from audit_finding import Finding

PERMISSIVE = re.compile(
    r"^(MIT(-0)?|BSD-\d-Clause.*|0BSD|Apache-[12]\.\d|ISC|Unlicense|Zlib|PSF-2\.0|Python-2\.0(\.1)?|"
    r"CC0-1\.0|CC-BY-[34]\.0|BlueOak-1\.0\.0|BSL-1\.0|WTFPL|X11|UPL-1\.0|Unicode-.*|OFL-1\.1|"
    r"Artistic-2\.0|HPND|MIT-CMU|NCSA|PostgreSQL)$",
    re.IGNORECASE,
)
WEAK = re.compile(r"^(LGPL-.*|MPL-.*|EPL-.*|CDDL-.*|CC-BY-SA-.*)$", re.IGNORECASE)
COPYLEFT = re.compile(r"^(GPL-.*|EUPL-.*|OSL-.*|CPAL-.*|RPL-.*)$", re.IGNORECASE)
FORBIDDEN = re.compile(r"^(AGPL-.*|SSPL-.*|BUSL-.*|Commons-Clause|CC-BY-NC.*|Elastic-2\.0|PolyForm-.*)$", re.IGNORECASE)
KINDS = ("permissive", "weak copyleft", "unknown", "copyleft", "forbidden")  # from best to worst
CLASSIFIERS = {
    "MIT License": "MIT",
    "BSD License": "BSD-3-Clause",
    "Apache Software License": "Apache-2.0",
    "ISC License (ISCL)": "ISC",
    "Mozilla Public License 2.0 (MPL 2.0)": "MPL-2.0",
    "Python Software Foundation License": "PSF-2.0",
    "The Unlicense (Unlicense)": "Unlicense",
    "GNU General Public License v2 (GPLv2)": "GPL-2.0-only",
    "GNU General Public License v3 (GPLv3)": "GPL-3.0-only",
    "GNU General Public License v2 or later (GPLv2+)": "GPL-2.0-or-later",
    "GNU Lesser General Public License v2 or later (LGPLv2+)": "LGPL-2.1-or-later",
    "GNU Lesser General Public License v3 (LGPLv3)": "LGPL-3.0-only",
    "GNU Affero General Public License v3": "AGPL-3.0-only",
}
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^]]*\])?==([^\s;#]+)")


def kind(expression: str) -> str:
    """How free a licence expression is: of OR the best choice counts, of AND (and WITH) the worst."""

    def one(spdx: str) -> str:
        spdx = spdx.strip("() ").removesuffix("+")
        for name, pattern in (
            ("forbidden", FORBIDDEN),
            ("copyleft", COPYLEFT),
            ("weak copyleft", WEAK),
            ("permissive", PERMISSIVE),
        ):
            if pattern.match(spdx):
                return name
        return "unknown"

    if not expression.strip():
        return "unknown"
    choices = [[one(t) for t in re.split(r"\s+(?:AND|WITH)\s+", part)] for part in re.split(r"\s+OR\s+", expression)]
    return min((max(c, key=KINDS.index) for c in choices), key=KINDS.index)


def _npm_licence(value) -> str:
    if isinstance(value, dict):
        return value.get("type", "")
    if isinstance(value, list):
        return " OR ".join(_npm_licence(v) for v in value)
    return value if isinstance(value, str) else ""


def npm_components(lock: dict, target: str) -> list[dict]:
    """Every package in a package-lock.json (v2, v3) with its licence, as the lock file records it."""
    out = []
    for key, p in lock.get("packages", {}).items():
        if not key:
            continue
        name = p.get("name") or key.rsplit("node_modules/", 1)[-1]
        out.append(
            {
                "ecosystem": "npm",
                "name": name,
                "version": p.get("version", ""),
                "licence": _npm_licence(p.get("license")),
                "dev": bool(p.get("dev") or p.get("devOptional")),
                "target": target,
            }
        )
    return out


def pypi_licence(info: dict) -> str:
    """A PyPI release's licence: its SPDX expression (PEP 639), else a short licence field, else its classifiers."""
    if info.get("license_expression"):
        return info["license_expression"]
    text = (info.get("license") or "").strip()
    if text and len(text) <= 40 and "\n" not in text and kind(text) != "unknown":
        return text
    named = [
        CLASSIFIERS.get(c.rsplit(" :: ", 1)[-1]) for c in info.get("classifiers", []) if c.startswith("License ::")
    ]
    return " OR ".join(sorted({n for n in named if n})) or text[:40]


def pip_components(text: str, target: str, lookup) -> tuple[list[dict], list[str]]:
    out, unpinned = [], []
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line or line.startswith("-"):
            continue
        m = PIN.match(line)
        if not m:
            unpinned.append(f"{target}: {line} is not pinned (name==version): its licence cannot be known")
            continue
        out.append(
            {
                "ecosystem": "pypi",
                "name": m.group(1).lower(),
                "version": m.group(2),
                "licence": lookup(m.group(1), m.group(2)),
                "dev": target.replace("\\", "/").startswith("crissp/"),  # F-189: crissp's own tools never ship
                "target": target,
            }
        )
    return out, unpinned


def pypi_lookup(cache: Path, fetcher=None):
    """name, version → its licence from PyPI's JSON, kept in the crissp cache (a release never changes)."""
    known = json.loads(cache.read_text()) if cache.is_file() else {}

    def lookup(name: str, version: str) -> str:
        key = f"{name.lower()}=={version}"
        if key not in known:
            url = f"https://pypi.org/pypi/{name}/{version}/json"
            known[key] = pypi_licence(json.loads((fetcher or tools.fetch)(url))["info"])
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps(known, indent=1, sort_keys=True) + "\n")
        return known[key]

    return lookup


def purl(c: dict) -> str:
    name = c["name"].replace("@", "%40") if c["ecosystem"] == "npm" else c["name"]
    return f"pkg:{c['ecosystem']}/{name}@{c['version']}"


def sbom(components: list[dict], product: str, version: str, on: datetime.date) -> dict:
    """A CycloneDX 1.6 SBOM: every component with its version, purl and licence; dev-only ones are scope excluded."""
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.6",
        "version": 1,
        "metadata": {
            "timestamp": f"{on.isoformat()}T00:00:00Z",
            "tools": {"components": [{"type": "application", "name": "crissp"}]},
            "component": {"type": "application", "name": product, "version": version},
        },
        "components": [
            {
                "type": "library",
                "name": c["name"],
                "version": c["version"],
                "purl": purl(c),
                "scope": "excluded" if c["dev"] else "required",
                **({"licenses": [{"expression": c["licence"]}]} if c["licence"] else {}),
            }
            for c in sorted(components, key=lambda c: (c["ecosystem"], c["name"], c["version"]))
        ],
    }


def licence_findings(components: list[dict], policy: dict) -> list[dict]:
    """A licence a product may not ship blocks: forbidden (AGPL, SSPL, BUSL, non-commercial) and copyleft (GPL), and
    whatever licenses.block names. Weak copyleft and an unknown licence are listed. A dev-only package never ships:
    listed whatever its licence. licenses.allow: {package: why} allows a package for good."""
    allow, block = policy.get("allow", {}), set(policy.get("block", []))
    out = []
    for c in components:
        found = kind(c["licence"]) if not set(re.split(r"[\s()]+", c["licence"])) & block else "forbidden"
        if found == "permissive":
            continue
        severity = {"forbidden": "CRITICAL", "copyleft": "HIGH", "weak copyleft": "MEDIUM", "unknown": "MEDIUM"}[found]
        why = allow.get(c["name"])
        blocks = found in ("forbidden", "copyleft") and not c["dev"] and not why
        out.append(
            {
                **Finding(
                    "licence",
                    c["target"],
                    c["name"],
                    c["version"],
                    c["licence"] or "no licence",
                    severity,
                    f"allowed: {why}" if why else "dev only, never shipped" if c["dev"] else "",
                    f"{found} licence",
                    blocks,
                ).said()
            }
        )
    return out
