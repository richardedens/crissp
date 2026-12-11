"""The accepted risks (crissp/testsuite/accepted-risks.json) of a scan (lib/audit.py): an acceptance holds for at most
90 days, with why and by whom, one reason written per risk, an image's finding only by one that names the image, and the
list only as the product owner approved it (F-174, F-176). Standard library only."""

import datetime
import json
from pathlib import Path

import gatekeep  # F-176: an acceptance holds only as the product owner approved it
import guards  # crissp's own checkout is held by its review

MAX_DAYS = 90
NEEDED = ("id", "package", "why", "by", "since", "until")
COPIED = 3  # F-176: this many acceptances with one reason are a reason copied, not one written per risk


def _date(text: str) -> datetime.date:
    return datetime.date.fromisoformat(text)


def apply_accepted(findings: list[dict], accepted: dict, on: datetime.date) -> tuple[list[dict], list[str]]:
    valid, problems = [], []
    copied = copied_reasons(accepted.get("accepted", []))
    problems += [
        f"{n} accepted risks give the same why ({why[:60]!r}): one reason per risk, written for it; none of them holds"
        for why, n in copied.items()
    ]
    for r in accepted.get("accepted", []):
        why = None if _reason(r) in copied and _complete(r) else risk_problem(r, on)
        if why:
            problems.append(f"accepted risk {r.get('id', '?')} ({r.get('package', '?')}){why}")
        elif _reason(r) not in copied:
            valid.append(r)
    out, unscoped = [], {}
    for f in findings:
        hit = accepted_by(f, valid, unscoped)
        out.append({**f, "blocks": False, "accepted": f"{hit['by']} until {hit['until']}: {hit['why']}"} if hit else f)
    problems += [
        f"accepted risk {r['id']} ({r['package']}) is found in an image: name the image it holds for (image), one "
        "entry per image"
        for r in unscoped.values()
    ]
    return out, problems


def _complete(r: dict) -> bool:
    return all(str(r.get(k) or "").strip() for k in NEEDED)


def risk_problem(r: dict, on: datetime.date) -> str | None:
    """What is wrong with one acceptance (said after its name), or None when it holds on that day."""
    if not _complete(r):
        return " needs id, package, why, by, since and until"
    if "image" in r and (not isinstance(r["image"], str) or not r["image"].strip() or "*" in r["image"]):
        return f": image names one image (one entry per image), not {r['image']!r}"
    try:
        since, until = _date(r["since"]), _date(r["until"])
    except ValueError:
        return ": dates are YYYY-MM-DD"
    return period_problem(since, until, on)


def period_problem(since: datetime.date, until: datetime.date, on: datetime.date) -> str | None:
    """What is wrong with an acceptance's period on that day, the first that is, or None."""
    wrong = (
        (until < since, " ends before it starts"),
        ((until - since).days > MAX_DAYS, f": an acceptance lasts at most {MAX_DAYS} days"),
        (until < on, f" expired on {until}: fix it or accept it again"),
    )
    return next((why for found, why in wrong if found), None)


def _reason(risk: dict) -> str:
    return " ".join(str(risk.get("why") or "").lower().split())


def copied_reasons(risks: list) -> dict[str, int]:
    """The reasons (normalised) that COPIED or more acceptances give, with how many."""
    counts: dict[str, int] = {}
    for r in risks:
        if isinstance(r, dict) and _reason(r):
            counts[_reason(r)] = counts.get(_reason(r), 0) + 1
    return {why: n for why, n in counts.items() if n >= COPIED}


def vetted(root: Path, path: Path) -> tuple[dict, list[str]]:
    """F-176: the accepted risks, only as the product owner approved them (`crissp approve`, at a terminal): an
    acceptance list nobody approved accepts nothing, and says so. crissp's own checkout is held by its review."""
    try:
        data = json.loads(path.read_text()) if path.is_file() else {"accepted": []}
    except ValueError:
        return {"accepted": []}, [f"{path.relative_to(root)} is not JSON: it accepts nothing"]
    if not isinstance(data, dict) or not isinstance(data.get("accepted", []), list):
        return {"accepted": []}, [f'{path.relative_to(root)} is not {{"accepted": [...]}}: it accepts nothing']
    rel = str(path.relative_to(root))
    if not data.get("accepted") or guards.is_engine(root) or gatekeep.approved(root, rel, path.read_bytes()):
        return data, []
    return {"accepted": []}, [
        f"{rel} is not approved as it is now: it accepts nothing until the product owner runs "
        f'`crissp approve {rel} --why "..."`'
    ]


def accepted_by(finding: dict, valid: list[dict], unscoped: dict) -> dict | None:
    """The acceptance that holds for a finding. F-174: an image's finding only by one that names the image; one that
    names none is kept in unscoped (by id), to be said."""
    same = [r for r in valid if r["package"] == finding["package"] and r["id"] in (finding["id"], *finding["aliases"])]
    if not str(finding.get("target", "")).startswith("image "):
        return same[0] if same else None
    hit = next((r for r in same if holds_for(r, finding["target"])), None)
    if hit is None:
        unscoped.update({r["id"]: r for r in same if not r.get("image")})
    return hit


def holds_for(risk: dict, target: str) -> bool:
    """F-174: an acceptance with image holds for that image's findings only (its name as the finding names it)."""
    image = str(risk.get("image") or "")
    return bool(image) and (target == f"image {image}" or target.startswith(f"image {image} ("))
