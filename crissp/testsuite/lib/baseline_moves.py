"""How a baseline may move without the product owner (F-176, E12-F1-06): lib/gatekeep.py judges each change by these.

A baseline only gets stricter: "down" (findings, complexity: no number up, none new), "up" (coverage: none down, none
gone), "grows" (the clean parts: every part still clean). A new accepted reason is never stricter. Once, when a
baseline's recorded limits came down to crissp's stricter ones (lib/baseline_limits.py), it takes in what is over them
as it is: the quality ratchet what was within the old limit (it could not hold it before), a lint folder's part the
limit rules' findings; and the clean parts may narrow. Once, when the quality ratchet's record first names the test
files (E11-F1-07), it takes in the long ones as they are. A recorded limit that went up or was dropped is never stricter.
Standard library only.
"""

from baseline_limits import LINT_PARTS, QUALITY_KINDS, TEST_FILES, limit_rule, raised, recorded, tightened
from quality_files import is_test


def numbers(data, path: str = "") -> dict[str, float]:
    """Every number in a JSON value, by its path (a baseline's entries)."""
    if isinstance(data, bool):
        return {}
    if isinstance(data, (int, float)):
        return {path: float(data)}
    if isinstance(data, dict):
        return {k: v for key, value in data.items() for k, v in numbers(value, f"{path}/{key}").items()}
    if isinstance(data, list):
        return {k: v for i, value in enumerate(data) for k, v in numbers(value, f"{path}/{i}").items()}
    return {}


def _no_new_reason(before: dict, after: dict) -> bool:
    return len(after.get("accepted") or []) <= len(before.get("accepted") or [])


def down(before: dict, after: dict) -> bool:
    """No number went up and none appeared (a new entry is a new finding)."""
    was, now = numbers(before), numbers(after)
    return _no_new_reason(before, after) and all(k in was and v <= was[k] for k, v in now.items())


def up(before: dict, after: dict) -> bool:
    """No number went down and none disappeared (a file's coverage left out)."""
    was, now = numbers(before), numbers(after)
    return _no_new_reason(before, after) and all(k in now and now[k] >= v for k, v in was.items())


def grows(before: dict, after: dict) -> bool:
    """Every part that was clean still is: there itself, or under a wider part now (clean() holds that it is a list)."""
    now = after["clean"]
    return all(any(p == q or p.startswith(f"{q}/") for q in now) for p in before.get("clean") or [])


def _records(before, after) -> tuple[dict, dict] | None:
    """Both records of the limits (the limits before E12-F1-04 for none), or None when one went up or was dropped."""
    was, now = recorded(before), recorded(after)
    return None if raised(was, now) else (was, now)


def _within(entries, held, limit: int) -> dict:
    """The entries without those a take-in may add: new ones within the old limit."""
    held = held if isinstance(held, dict) else {}
    return {k: v for k, v in entries.items() if k in held or not isinstance(v, int) or v > limit}


def _untested(entries: dict, held, was: dict) -> dict:
    """The long files without the test files a take-in may add: new ones, when the record before did not name them."""
    if TEST_FILES in was:
        return entries
    held = held if isinstance(held, dict) else {}
    return {k: v for k, v in entries.items() if k in held or not is_test(k)}


def _without_take_in(before: dict, rest: dict, was: dict) -> dict:
    """The quality baseline after the change, without what a take-in at stricter limits may add."""
    out = dict(rest)
    for kind, limit in QUALITY_KINDS.items():
        if isinstance(out.get(kind), dict):
            out[kind] = _within(out[kind], before.get(kind), was[limit])
    if isinstance(out.get("long_files"), dict):
        out["long_files"] = _untested(out["long_files"], before.get("long_files"), was)
    return out


def quality(before: dict, after: dict) -> bool:
    """The quality ratchet's baseline: down, or the take-in at stricter limits."""
    records = _records(before.get("limits"), after.get("limits"))
    if records is None:
        return False
    was, now = records
    rest = {k: v for k, v in after.items() if k != "limits"}
    if tightened(now, was):
        rest = _without_take_in(before, rest, was)
    return down({k: v for k, v in before.items() if k != "limits"}, rest)


def _part_rest(part: str, value, taking: bool):
    """A lint folder's part without what a take-in may add: the limit rules' counts."""
    if not taking or not isinstance(value, dict):
        return value
    if part == "functions":
        return {name: {r: n for r, n in rules.items() if not limit_rule(r)} for name, rules in value.items()}
    return {
        file: {**entry, "rules": {r: n for r, n in entry.get("rules", {}).items() if not limit_rule(r)}}
        for file, entry in value.items()
    }


def _folder_rest(before: dict, after: dict) -> dict | None:
    """A lint folder after the change, without its records and what its take-in may add; None: a loosened record."""
    out = {k: v for k, v in after.items() if k != "limits"}
    for part in LINT_PARTS:
        records = _records((before.get("limits") or {}).get(part), (after.get("limits") or {}).get(part))
        if records is None:
            return None
        if part in out:
            out[part] = _part_rest(part, out[part], bool(tightened(records[1], records[0])))
    return out


def lint(before: dict, after: dict) -> bool:
    """The lint baseline: down, or each folder's take-in at its part's stricter limits."""
    was, now = before.get("folders") or {}, after.get("folders") or {}
    rest = {
        key: _folder_rest(was.get(key) or {}, entry) if isinstance(entry, dict) else entry for key, entry in now.items()
    }
    if None in rest.values():
        return False
    held = {key: {k: v for k, v in entry.items() if k != "limits"} for key, entry in was.items()}
    return down({**before, "folders": held}, {**after, "folders": rest})


def clean(before: dict, after: dict) -> bool:
    """The clean parts: they grow, or narrow once with their limits coming down."""
    records = _records(before.get("limits"), after.get("limits"))
    if records is None or not isinstance(after.get("clean"), list):
        return False
    return bool(tightened(records[1], records[0])) or grows(before, after)
