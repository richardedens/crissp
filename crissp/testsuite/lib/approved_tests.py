"""What crissp approve test approves (E12-F2-06, D-09): an item's tests, per acceptance criterion, as the customer reads
them (an API test's request and expected answer, a journey's steps in words), held by the hash of their content.

    paths(root, item)          the item's test files: tests/api/<item>.json, tests/ui/<item>.json, tests/ui/<item>-*.json
    cases(data)                {criterion: [every JSON object in the file that names that criterion]}
    wanted(root, item, crit)   one Wanted per file and criterion (every criterion when crit is "")
    shown(wanted)              what the product owner sees before their yes: the cases and the hash
    entries(wanted, said)      the kind-test entries for approvals.json; merged(old, new) puts them in
    forged(changes, read, trust)  each new kind-test entry in a change of approvals.json that crissp approve could
                               not have written: a field off, a hash that is not the test's content, or a route that
                               is none of the three without a trusted platform's signature of that very content

A hand-written entry with the right hash and a route of the three still passes, as a gate's does: the agents' guard
refuses the write itself, and the review of the pull request is the backstop. Standard library only.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

import signed
from approvals_file import APPROVALS, Said, parse, sha

ITEM = re.compile(r"E\d+-F\d+-\d+")
CRITERION = re.compile(r"AC-\d+")
ROUTES = ("Claude Code", "Mistral Vibe", "terminal")  # any other route is a platform: it holds with its signature
FIELDS = ("kind", "item", "criterion", "path", "sha256", "route", "by", "at")
SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class Wanted:
    """One test to approve: the item, its criterion, the file, its normalised content and what names the criterion."""

    item: str
    criterion: str
    path: str
    content: bytes
    cases: list

    @property
    def sha256(self) -> str:
        return sha(self.content)


def valid(item: str, criterion: str) -> bool:
    return bool(ITEM.fullmatch(item)) and (criterion == "" or bool(CRITERION.fullmatch(criterion)))


def normalised(data: bytes) -> bytes:
    """The content as it is hashed: LF line endings, no trailing whitespace, one final newline."""
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return ("\n".join(line.rstrip() for line in text.split("\n")).strip("\n") + "\n").encode()


def digest(data: bytes) -> str:
    return sha(normalised(data))


def paths(root: Path, item: str) -> list[str]:
    root = Path(root)
    found = [root / "tests" / "api" / f"{item}.json", root / "tests" / "ui" / f"{item}.json"]
    found += sorted((root / "tests" / "ui").glob(f"{item}-*.json"))
    return [p.relative_to(root).as_posix() for p in found if p.is_file()]


def _named(node, out: dict[str, list]) -> None:
    if isinstance(node, list):
        for value in node:
            _named(value, out)
        return
    if not isinstance(node, dict):
        return
    criterion = node.get("criterion")
    if isinstance(criterion, str) and CRITERION.fullmatch(criterion):
        out.setdefault(criterion, []).append(node)
    for value in node.values():
        _named(value, out)


def cases(data: bytes) -> dict[str, list]:
    try:
        parsed = json.loads(data)
    except ValueError:
        return {}
    found: dict[str, list] = {}
    _named(parsed, found)
    return found


def wanted(root: Path, item: str, criterion: str) -> list[Wanted]:
    out = []
    for path in paths(root, item):
        content = normalised((Path(root) / path).read_bytes())
        for crit, named in sorted(cases(content).items()):
            if criterion in ("", crit):
                out.append(Wanted(item, crit, path, content, named))
    return out


def contents(wanted_tests: list[Wanted]) -> list[tuple[str, bytes | None]]:
    """Each file once, by its normalised content: what the question's code and a platform's signature bind."""
    return list({w.path: w.content for w in wanted_tests}.items())


def why(item: str, criterion: str) -> str:
    return f"the tests of {item} {criterion or 'every criterion'}, as the specification"


def shown(wanted_tests: list[Wanted]) -> str:
    blocks = []
    for w in wanted_tests:
        lines = [f"{w.item} {w.criterion}: {w.path} (sha256 {w.sha256[:12]})"]
        lines += [
            "  " + line for case in w.cases for line in json.dumps(case, indent=1, ensure_ascii=False).split("\n")
        ]
        blocks.append("\n".join(lines))
    return "\n".join(blocks)


def entries(wanted_tests: list[Wanted], said: Said) -> list[dict]:
    keeps = {"signed": said.signed} if said.signed else {}
    return [
        {
            "kind": "test",
            "item": w.item,
            "criterion": w.criterion,
            "path": w.path,
            "sha256": w.sha256,
            "route": said.route,
            "by": said.by,
            "at": said.at,
        }
        | keeps
        for w in wanted_tests
    ]


def _key(entry: dict) -> tuple:
    return entry.get("kind"), entry.get("item"), entry.get("criterion"), entry.get("path")


def replaces(new: list[dict], entry: dict) -> bool:
    """One of the new entries approves the same test (kind, item, criterion, path) as this one."""
    return entry.get("kind") == "test" and _key(entry) in {_key(e) for e in new}


def merged(old: list[dict], new: list[dict]) -> list[dict]:
    """The approvals with the new entries, each replacing the one for the same test."""
    return [a for a in old if not replaces(new, a)] + new


# --- a planted approval ---


def _well_formed(entry: dict) -> bool:
    if not all(isinstance(entry.get(f), str) and entry[f].strip() for f in FIELDS):
        return False
    shaped = valid(entry["item"], entry["criterion"]) and entry["criterion"]
    return bool(shaped) and bool(SHA256.fullmatch(entry["sha256"]))


def _signed_by_platform(entry: dict, trust: list[tuple[str, str]]) -> bool:
    """A platform's route holds when a key the project trusts for it signed this very content of the test."""
    token = entry.get("signed")
    if not isinstance(token, str):
        return False
    payload = next((p for via, key in trust if via == entry["route"] and (p := signed.read(token, key))), None)
    files = payload.get("files") if payload else None
    return (
        isinstance(files, dict) and payload.get("via") == entry["route"] and files.get(entry["path"]) == entry["sha256"]
    )


def _forgery(entry: dict, read, trust: list[tuple[str, str]]) -> str | None:
    """Why crissp approve could not have written this kind-test entry, or None."""
    if not _well_formed(entry):
        return "is not one crissp approve writes (kind, item, criterion, path, sha256, route, by, at)"
    content = read(entry["path"])
    if content is None or digest(content) != entry["sha256"]:
        return f"has a hash that is not the content of {entry['path']}"
    if entry["route"] not in ROUTES and not _signed_by_platform(entry, trust):
        return f"names the route {entry['route']!r}, with no signature of a key the project trusts for it"
    return None


def forged(changes: list[tuple[str, bytes | None, bytes | None]], read, trust: list[tuple[str, str]]) -> list[str]:
    """Each kind-test entry approvals.json gained in these changes that crissp approve could not have written."""
    old, new = next(((o, n) for rel, o, n in changes if rel == APPROVALS), (None, None))
    before = parse(old)
    out = []
    for entry in (e for e in parse(new) if e.get("kind") == "test" and e not in before):
        why_not = _forgery(entry, read, trust)
        if why_not:
            out.append(
                f"{APPROVALS}: the approval of the test {entry.get('path')} ({entry.get('item')} "
                f"{entry.get('criterion')}) {why_not}. Only `crissp approve test <item> <criterion>` writes it, after "
                "the product owner's yes."
            )
    return out
