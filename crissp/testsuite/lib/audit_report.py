"""A scan's report as the person reads it (lib/audit.py scans): what was scanned and not, each problem and finding, and
the verdict. Pure: a report in, text out. Standard library only."""

NOT_GREEN = {
    "audit": "Not green: update the package or image to the fixed version, or accept it for a while with a reason in "
    "crissp/testsuite/accepted-risks.json (at most 90 days).",
    "secrets": "Not green: a secret in git has leaked. Rotate it first, then remove it from the history; a hit in a test "
    "file is most often a fake, so check that first. A finding that "
    "is no secret is allowed in .gitleaks.toml by its file and value ([[allowlists]], with a description "
    "saying why), never by its commit: a .gitleaksignore fingerprint misses in a shallow clone.",
    "sast": "Not green: change the code (each finding says why), or accept it for a while with a reason in "
    "crissp/testsuite/accepted-risks.json (at most 90 days).",
    "dast": "Not green: fix what the running app says (a header, a cookie flag, a leak), or accept it for a while with "
    "a reason in crissp/testsuite/accepted-risks.json (at most 90 days). A rule that does not apply goes into "
    "the project's ZAP rules file (audit.dast.rules) as IGNORE, with why.",
    "licenses": "Not green: replace the package, or allow it for good with why in suites.json (audit.licenses.allow: "
    "{package: why}) once it is clear the product may ship it.",
}


def image_notes(found: list[dict]) -> list[str]:
    """F-163/F-164: which images never ship, and which were scanned as this machine has them."""
    lines = []
    for i in found:
        if i["role"] == "build":
            lines.append(f"note     build stage only, never ships: {i['image']} (its CVEs still count)")
        if i.get("built"):
            fresh = (
                f"built here from {i['compose']}: `docker compose -f {i['compose']} build {i['service']}` first, or "
                "set audit.build_images, to scan what its Dockerfile makes now"
                if i.get("compose")
                else "docker pull it for the current one"
            )
            lines.append(f"note     scanned as this machine has it: {i['image']} (local, built {i['built']}); {fresh}")
    return lines


def notes(report: dict) -> list[str]:
    """What was not scanned and why: the project's own images, the images' roles and copies, the places not there."""
    return [
        *(
            f"note     not scanned yet (needs a Docker build): {image} — its base image and its dependencies are "
            "scanned above"
            for image in report["not_scanned"]
        ),
        *image_notes(report.get("images", [])),
        *(f"note     not there yet, not scanned: {path}" for path in report.get("absent", [])),
    ]


def blocking_line(f: dict, fix: str) -> str:
    """A finding that blocks, with its fix when there is one."""
    fixed = f" — {fix}{f['fixed']}" if f["fixed"] else ""
    return (
        f"BLOCKING {f['severity']:<8} {f['id']}  {f['package']} {f['installed']}  ({f['target']}): {f['title']}{fixed}"
    )


def listed_line(f: dict, fix: str) -> str:
    """A finding that does not block: why it is accepted, else its fix, else its title."""
    fixed = f"{fix}{f['fixed']}" if f["fixed"] else ""  # F-210: "fixed in " alone was said when there is no fix
    note = f"accepted: {f['accepted']}" if f.get("accepted") else fixed or f["title"]
    return f"listed   {f['severity']:<8} {f['id']}  {f['package']} {f['installed']}  ({f['target']}): {note}"


def clean_line(kind: str, report: dict, listed: list[dict]) -> str:
    """A scan of this kind that found nothing that blocks, with how much it listed."""
    if kind == "sast":
        return f"No unsafe code blocks ({len(listed)} listed for review)."
    if kind == "dast":
        return f"No high or medium risk on the app ({len(listed)} listed)."
    if kind == "licenses":
        n = report["components"]
        return (
            f"No licence blocks: {n} component{'' if n == 1 else 's'} in results/sbom.cdx.json ({len(listed)} listed)."
        )
    return f"No known vulnerability blocks ({len(listed)} listed)."


def verdict(kind: str, report: dict, listed: list[dict]) -> str:
    """The report's last line: not green, or what a clean scan of this kind says."""
    if report["blocking"] or report["problems"]:
        return NOT_GREEN[kind]
    if kind == "secrets":
        return "No secret found."
    if not report["scanned"]:
        return f"Nothing to {'scan' if kind == 'sast' else 'audit'} yet: none of the places suites.json names is here."
    return clean_line(kind, report, listed)


def render(report: dict) -> str:
    """A scan's report as the person reads it: what was scanned and not, each problem and finding, the verdict."""
    kind = report.get("kind", "audit")
    fix = "fixed in " if kind == "audit" else ""
    listed = [f for f in report["findings"] if not f["blocks"]]
    lines = [
        f"Scanned: {len(report['scanned'])} — " + "; ".join(report["scanned"]),
        *notes(report),
        *(f"PROBLEM  {p}" for p in report["problems"]),
        *(blocking_line(f, fix) for f in report["blocking"]),
        *(listed_line(f, fix) for f in listed),
        verdict(kind, report, listed),
    ]
    return "\n".join(lines)
