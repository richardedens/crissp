"""How a scan of lib/audit.py runs and says what it found: the pinned scanner (lib/tools.py), a scanner's JSON read into
findings or said as a problem, the report with the accepted risks applied, and the audit run that holds it all.
Standard library only."""

import datetime
import json
import os
from pathlib import Path

import tools
from audit_accepted import apply_accepted  # the accepted risks, as the product owner approved them
from audit_finding import Found


def binary(name: str) -> str:
    """The pinned scanner (lib/tools.py): fetched once, checksum-checked, never the one on the PATH."""
    return str(tools.ensure(name, dict(os.environ)))


def scanner(run, found: Found):
    """scan(label, argv, cwd, parse, *, target): run one scanner, its JSON parsed into found's findings, or a
    problem."""

    def scan(label: str, argv: list[str], cwd: Path, parse, *, target: str) -> None:
        code, out, err = run(argv, cwd)
        try:
            data = json.loads(out)
        except ValueError:
            found.problems.append(f"{label} could not run (exit {code}): {(err or out).strip()[-300:]}")
            return
        found.findings.extend(parse(data, target))
        found.scanned.append(label)

    return scan


def scan_report(kind: str, found: Found, on: datetime.date, accepted: dict, **more) -> dict:
    """A scan's report: what it scanned and found, the accepted risks applied on that day, and what blocks."""
    findings, invalid = apply_accepted(found.findings, accepted, on)
    return {
        "kind": kind,
        "date": on.isoformat(),
        "scanned": found.scanned,
        "not_scanned": [],
        "absent": found.absent,
        **more,
        "problems": found.problems + invalid,
        "findings": findings,
        "blocking": [f for f in findings if f["blocks"]],
    }


class Audit(Found):
    """One audit run: where it runs, how it runs a scanner, its configuration, and what it found so far."""

    def __init__(self, root: Path, run, conf: dict) -> None:
        super().__init__()
        self.root, self.run, self.conf = root, run, conf
        self.skip = conf.get("missing") == "skip"
        self.scan = scanner(run, self)

    def missing(self, place: str, problem: str) -> None:
        """A place the audit names that is not there: listed as absent (missing: skip), or a problem."""
        if self.skip:
            self.absent.append(place)
        else:
            self.problems.append(problem)

    def there(self, label: str, path: str, said: str = "") -> bool:
        """A place the audit names: there, or said missing (said: how, else "<label>: <path> is not there")."""
        if (self.root / path).exists():
            return True
        self.missing(path, said or f"{label}: {path} is not there")
        return False
