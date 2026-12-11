"""The secrets scan of lib/audit.py: the pinned gitleaks (lib/tools.py) over the git history, or over the files when
there is no git. It says where a secret is, never what it is (redacted, and the value is never read). The project's own
gitleaks configuration counts, as gitleaks reads it: .gitleaks.toml, .gitleaksignore and gitleaks:allow. Standard
library only."""

import datetime
import re
from pathlib import Path

import tools
from audit_finding import Finding, Found
from audit_scan import binary, scan_report, scanner  # how a scan runs and says what it found

TEST_FAKE = (
    "in a test file: check first whether it is a fake (then allow it in .gitleaks.toml, with why); a real one: rotate "
    "it, then remove it from the history"
)
_TEST = re.compile(r"(^|/)(tests?|__tests__|spec|fixtures?|testdata)/|(^|/)test_[^/]*$|[._-](test|spec)\.[^/]+$")


def in_tests(path: str) -> bool:
    """F-166: a test file, where a hit is most often a stand-in secret (a fake key, a token-named variable)."""
    return bool(_TEST.search(path))


def from_gitleaks(data: list, target: str) -> list[dict]:
    """Where a secret is, never what it is: the Secret and Match fields are not read."""
    out = []
    for leak in data or []:
        commit = (leak.get("Commit") or "")[:12]
        where = f"line {leak['StartLine']}" + (f" in {commit}" if commit else "")
        out.append(
            {
                **Finding(
                    "gitleaks",
                    target,
                    leak["File"],
                    where,
                    leak["RuleID"],
                    "HIGH",
                    TEST_FAKE if in_tests(leak["File"]) else "rotate it, then remove it from the history",
                    leak.get("Description", ""),
                    True,
                ).said(),
                "fingerprint": leak.get("Fingerprint", ""),
            }
        )
    return out


def gitleaks_argv(gitleaks: str, history: bool) -> list[str]:
    """gitleaks over the git history (or the files), redacted, its JSON report on stdout, never failing on a find."""
    return [
        gitleaks,
        "git" if history else "dir",
        "--no-banner",
        "--redact",
        "--report-format",
        "json",
        "--report-path",
        "-",
        "--exit-code",
        "0",
        "--log-level",
        "warn",
        ".",
    ]


def secrets_all(root: Path, run, on: datetime.date, accepted: dict) -> dict:
    """The pinned gitleaks over the git history (over the files when there is no git). The project's own gitleaks
    configuration counts as gitleaks reads it: .gitleaks.toml, .gitleaksignore, gitleaks:allow."""
    found = Found()
    try:
        gitleaks = binary("gitleaks")
    except tools.ToolError as e:
        found.problems.append(f"gitleaks: {e}")
        return scan_report("secrets", found, on, accepted)
    history = (root / ".git").exists()
    label, target = ("gitleaks git history", "git history") if history else ("gitleaks files", "files")
    scanner(run, found)(label, gitleaks_argv(gitleaks, history), root, from_gitleaks, target=target)
    return scan_report("secrets", found, on, accepted)
