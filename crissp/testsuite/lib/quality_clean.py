"""The quality ratchet's clean parts (E11-F2-02) and its take-in at stricter limits (E12-F1-06), for lib/quality.py.

crissp/testsuite/clean-paths.json holds the widest folders whose code has nothing over the limits, and the limits it
was taken at ({"clean": [...], "limits": {...}}). A clean part stays clean: a function or file over the limits in one
is a regression, even with --accept, and the list only grows. Once, when crissp's limits are stricter than the
recorded ones (lib/baseline_limits.py: none recorded is the limits before E12-F1-04), the list narrows to the parts still clean,
and the ratchet's baseline takes in what is over the new limits and was within the old ones (it could not hold it
before), as it is. Standard library only.
"""

import json
from pathlib import Path

import baseline_limits

CLEAN = "crissp/testsuite/clean-paths.json"
TAKEN = "took in what is over crissp's stricter limits, once"


def widest(paths) -> list[str]:
    """The parts that are not inside another one of them."""
    paths = set(paths)
    return sorted(p for p in paths if not any(p.startswith(f"{q}/") for q in paths))


def over(measured: dict) -> list[tuple[str, str]]:
    """Each function or file over the limits: (how it is named, its file)."""
    kinds = baseline_limits.QUALITY_KINDS
    return [(key, entry["file"]) for kind in kinds for key, entry in measured.get(kind, {}).items()]


def _clean_folders(code: list[str], measured: dict) -> set[str]:
    """Every folder of the code with nothing over the limits in it."""
    dirty = {file for _, file in over(measured)}
    folders = {str(p) for f in code for p in Path(f).parents if str(p) != "."}
    return {d for d in folders if not any(f.startswith(f"{d}/") for f in dirty)}


def clean_parts(code: list[str], measured: dict) -> list[str]:
    """The widest folders whose code has nothing over the limits."""
    return widest(_clean_folders(code, measured))


def narrowed(recorded: list[str], code: list[str], measured: dict) -> list[str]:
    """The recorded parts, each narrowed to what is still clean in it."""
    clean = _clean_folders(code, measured)
    return widest(p for p in clean if any(p == r or p.startswith(f"{r}/") for r in recorded))


def _not_clean(recorded: list[str], measured: dict) -> list[str]:
    return [
        f"{key} is in {part}, a clean part, and a clean part stays clean (an accepted reason does not take it): "
        "simplify it"
        for key, file in over(measured)
        for part in recorded
        if file.startswith(f"{part}/")
    ]


def _recorded(data: dict | None, hard: dict[str, int], code: list[str], measured: dict) -> list[str]:
    """The clean parts recorded; narrowed to what is still clean when crissp's limits are stricter than theirs."""
    if data is None:
        return []
    if baseline_limits.tightened(hard, baseline_limits.recorded(data.get("limits"))):
        return narrowed(data.get("clean", []), code, measured)
    return data.get("clean", [])


def keep_clean(root: Path, code: list[str], measured: dict) -> tuple[list[str], list[str]]:
    """What spoils a clean part, and the clean parts now (written with their limits when they moved)."""
    path, hard = root / CLEAN, baseline_limits.held(root)
    data = json.loads(path.read_text()) if path.is_file() else None
    recorded = _recorded(data, hard, code, measured)
    spoiled = _not_clean(recorded, measured)
    if spoiled:
        return spoiled, recorded
    now = widest([*recorded, *clean_parts(code, measured)])
    body = {"clean": now, "limits": hard}
    if (now or data is not None) and body != data:
        path.write_text(json.dumps(body, indent=1) + "\n")
    return [], now


def taken_in(baseline: dict | None, now: dict, hard: dict[str, int]) -> dict | None:
    """The ratchet's baseline with what is over stricter limits taken in: each new function or file within the limit
    the baseline was taken at, as it is now (a measure it does not hold yet is taken whole by lib/quality.py)."""
    if baseline is None:
        return None
    was = baseline_limits.recorded(baseline.get("limits"))
    if not baseline_limits.tightened(hard, was):
        return baseline
    out = dict(baseline)
    for kind, limit in baseline_limits.QUALITY_KINDS.items():
        held = baseline.get(kind)
        if isinstance(held, dict) and kind in now:
            out[kind] = held | {k: v for k, v in now[kind].items() if k not in held and v <= was[limit]}
    return out
