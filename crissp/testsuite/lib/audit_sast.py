"""SAST of lib/audit.py: the pinned Semgrep, offline (metrics off, no registry), with crissp's rules
(crissp/testsuite/sast: Python, JavaScript, TypeScript, JSX) and the rules folders the project names (sast_rules), on
the code it names (sast). An ERROR blocks; a WARNING is listed for review. The project's .semgrepignore and .gitignore
count (Semgrep reads both); the build folders (lib/sources.py) are always left out (F-150). Standard library only."""

import datetime
from pathlib import Path

import sources
from audit_finding import Finding
from audit_scan import Audit, scan_report  # how a scan runs and says what it found

SEMGREP = "semgrep==1.185.0"  # SAST, run offline with crissp's own rules (never the registry, metrics off)
RULES = Path(__file__).resolve().parents[1] / "sast"  # crissp's Semgrep rules, with their tests in sast/tests
# F-150: never a build folder (built code is not the project's code), also when the project's own .semgrepignore
# leaves Semgrep's defaults out
UNBUILT_SEMGREP = [x for name in sources.BUILD for x in ("--exclude", name)]
SEVERITY = {"ERROR": "HIGH", "WARNING": "MEDIUM"}


def from_semgrep(data: dict, target: str) -> list[dict]:
    """A finding names the file, the line, the rule and why; never the code it matched."""
    return [
        Finding(
            "semgrep",
            target,
            r["path"],
            f"line {r['start']['line']}",
            r["check_id"].rsplit(".", 1)[-1],
            SEVERITY.get(r["extra"]["severity"], "LOW"),
            "change the code",
            r["extra"].get("message", ""),
            r["extra"]["severity"] == "ERROR",
        ).said()
        for r in data.get("results", [])
    ]


def semgrep(*args: str) -> list[str]:
    return ["uv", "run", "--quiet", "--no-project", "--with", SEMGREP, "semgrep", *args]


def semgrep_scan(own: list[str], paths: list[str]) -> list[str]:
    """Semgrep on the paths with crissp's rules and the project's own, offline, never in a build folder."""
    configs = [x for rules in (str(RULES), *own) for x in ("--config", rules)]
    return semgrep(
        "scan", *configs, *UNBUILT_SEMGREP, "--json", "--metrics", "off", "--disable-version-check", "--quiet", *paths
    )


def semgrep_reader(problems: list[str]):
    """parse(data, target): Semgrep's findings, and each of its errors as a problem."""

    def parse(data: dict, target: str) -> list[dict]:
        problems.extend(
            f"semgrep: {e.get('type')}: {e.get('message', '')}".strip()
            for e in data.get("errors", [])
            if e.get("level") == "error"
        )
        return from_semgrep(data, target)

    return parse


def sast_all(root: Path, run, on: datetime.date, *, accepted: dict, conf: dict) -> dict:
    """The pinned Semgrep, offline, with crissp's rules and the project's own (audit.sast_rules), on the code the
    project names (audit.sast). The project's .semgrepignore counts; without one, Semgrep's defaults apply."""
    audit = Audit(root, run, conf)
    paths = [p for p in conf.get("sast", []) if audit.there("semgrep", p)]
    own = [r for r in conf.get("sast_rules", []) if audit.there("semgrep", r, f"semgrep: no rules at {r}")]
    if paths:
        label = f"semgrep {' '.join(paths)}"
        audit.scan(label, semgrep_scan(own, paths), root, semgrep_reader(audit.problems), target="code")
    elif not conf.get("sast") and not audit.skip:
        audit.problems.append("nothing to scan: name the code in crissp/testsuite/suites.json (audit, sast)")
    return scan_report("sast", audit, on, accepted)


def rules_test(root: Path, run) -> tuple[int, str]:
    """crissp's rules against their own tests (sast/tests): each must match what it should and leave the rest."""
    code, out, err = run(semgrep("--test", "--metrics", "off", "--config", str(RULES), str(RULES / "tests")), root)
    return code, (out + err).strip()
