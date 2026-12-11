"""The backlog's own files, read and written in their own format (crissp/backlog/: the epics E<n>-<slug>.md,
FINDINGS.md, DECISIONS.md): the one parser and the one writer, and the backlog tools they answer (backlog, finding,
decision, epic, feature, item: TOOLS). The crissp tool (server.py) offers them, and the UX suite, the board and the
stages reach them through the tool.

The backlog is three levels: epic (E8) → feature (E8-F1) → PBI (E8-F1-01). Items from before features (E1-01) are read
and moved as they are until they are regrouped. Every write is all or nothing; nothing here moves work to done: only the
product owner accepts. Standard library only.
"""

import datetime
import os
import re
import textwrap
from pathlib import Path

ITEM = re.compile(
    r"^### (E\d+(?:-F\d+)?-\d+) · (.+?)\s+\[(todo|doing|review|done|parked)\](?:\s+\[(\w+)\])?", re.MULTILINE
)
FEATURE = re.compile(r"^## (E\d+-F\d+) · (.+?)\s+\[(todo|doing|review|done|parked)\]", re.MULTILINE)
EPIC = re.compile(r"^# (E\d+) · (.+)$", re.MULTILINE)
HEADING = re.compile(r"^#{1,3} ", re.MULTILINE)
ROW = re.compile(r"^\|\s*(~~)?([FD]-\d+)(?:~~)?\s*\|(.*)\|\s*$", re.MULTILINE)
STATUSES = ("todo", "doing", "review", "done", "parked")
SIZES = ("S", "M", "L")
MAIN = " For the main session only: agents never edit the backlog."
# the backlog's tools as the crissp tool offers them (server.py's TOOLS): what each answers or writes, what it needs
TOOLS = [
    {
        "name": "backlog",
        "description": "Exactly the backlog lines asked for, instead of reading the backlog files: one finding, decision or "
        "item by id (F-12, D-05, E7-01), the items with a status, or the open findings or decisions.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "id": {"type": "string", "description": "F-<n>, D-<n>, E<n>, E<n>-F<m> or E<n>-F<m>-<nn>"},
                "status": {
                    "type": "string",
                    "enum": list(STATUSES),
                    "description": "the features and PBIs with this status",
                },
                "open": {
                    "type": "string",
                    "enum": ["findings", "decisions"],
                    "description": "the open findings or decisions",
                },
            },
        },
    },
    {
        "name": "finding",
        "description": "Write a new finding (observation) into FINDINGS.md under the next F-number; answers its id."
        + MAIN,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["seen", "observation", "goes_to"],
            "properties": {
                "seen": {"type": "string", "description": "where it was seen, with the date: `deploy.sh (2026-10-23)`"},
                "observation": {"type": "string", "description": "what was seen, in plain words"},
                "goes_to": {
                    "type": "string",
                    "description": "where it goes: an item (E5-01), a decision, a project, the product owner",
                },
            },
        },
    },
    {
        "name": "decision",
        "description": "Write a new open decision for the product owner (question, options, recommendation) under the next "
        "D-number, or record one the product owner took (id, decision): it moves to Taken." + MAIN,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "question": {"type": "string"},
                "options": {"type": "string", "description": "a) … · b) …"},
                "recommendation": {"type": "string", "description": "the option Claude recommends, and why"},
                "id": {"type": "string", "description": "D-<n>: the open decision the product owner took"},
                "decision": {
                    "type": "string",
                    "description": "what the product owner decided, in their words where possible",
                },
                "date": {"type": "string", "description": "YYYY-MM-DD; today when left out"},
            },
        },
    },
    {
        "name": "epic",
        "description": "Write a new epic (title, why): its own file E<n>-<slug>.md under the next E-number, listed in the "
        "backlog's README; then add its features with feature." + MAIN,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["title", "why"],
            "properties": {
                "title": {"type": "string"},
                "why": {
                    "type": "string",
                    "description": "why the epic exists, in the product owner's words where possible",
                },
            },
        },
    },
    {
        "name": "feature",
        "description": "Write a new feature into an open epic (epic, title, why) under the epic's next feature number "
        "(E8-F1) with status todo; then add its PBIs with item." + MAIN,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["epic", "title", "why"],
            "properties": {
                "epic": {"type": "string", "description": "E<n>, an open epic"},
                "title": {"type": "string"},
                "why": {"type": "string", "description": "what this feature gives the user"},
            },
        },
    },
    {
        "name": "item",
        "description": "Write a new PBI (backlog item) into a feature (feature, title, size, why, what, done_when, tests, "
        "standards, depends) under the feature's next number (E8-F1-01) with status todo, or move a PBI or a feature to "
        "another status (id, status). Never to done: only the product owner accepts." + MAIN,
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "feature": {"type": "string", "description": "E<n>-F<m>, a feature of an open epic"},
                "title": {"type": "string"},
                "size": {
                    "type": "string",
                    "enum": list(SIZES),
                    "description": "S ≤ half a day · M 1–2 days · L 3–5 days",
                },
                "why": {"type": "string"},
                "what": {"type": "string"},
                "done_when": {"type": "string", "description": "acceptance criteria, observable and testable"},
                "tests": {"type": "string", "description": "which tests prove it"},
                "standards": {
                    "type": "string",
                    "description": "the rules of the engineering standard that apply (E12-F1-02): IDs (MT-DB-002), "
                    "families (API-SEC-*), chapters (07); — when none. The agent gets exactly these when it picks the "
                    "PBI up",
                },
                "depends": {"type": "string", "description": "other items or decisions; — when none"},
                "id": {
                    "type": "string",
                    "description": "E<n>-F<m>-<nn> (a PBI) or E<n>-F<m> (a feature): what to move",
                },
                "status": {"type": "string", "enum": [s for s in STATUSES if s != "done"]},
            },
        },
    },
]


def backlog_dir(root: Path) -> Path:
    return root / "crissp" / "backlog"


def read(path: Path) -> str:
    try:
        return path.read_text()
    except OSError:
        return ""


def epic_files(root: Path) -> list[Path]:
    return sorted(backlog_dir(root).glob("E*.md")) + sorted((backlog_dir(root) / "done").glob("E*.md"))


def until(text: str, start: int, end: re.Pattern) -> str:
    """From start to the next heading the pattern names (or the end of the file)."""
    eol = text.find("\n", start)
    nxt = end.search(text, eol + 1) if eol != -1 else None
    return text[start : nxt.start() if nxt else len(text)].strip()


def items(root: Path) -> list[dict]:
    """Every PBI of every epic, open and done: id, title, status, size, the file and its whole block."""
    out = []
    for f in epic_files(root):
        text = read(f)
        for m in ITEM.finditer(text):
            out.append(
                {
                    "id": m.group(1),
                    "title": m.group(2).strip(),
                    "status": m.group(3),
                    "size": m.group(4) or "",
                    "file": str(f.relative_to(root)),
                    "block": until(text, m.start(), HEADING),
                }
            )
    return out


def features(root: Path) -> list[dict]:
    """Every feature of every epic, open and done: id, title, status, the file and its own lines (without its PBIs)."""
    out = []
    for f in epic_files(root):
        text = read(f)
        for m in FEATURE.finditer(text):
            out.append(
                {
                    "id": m.group(1),
                    "title": m.group(2).strip(),
                    "status": m.group(3),
                    "file": str(f.relative_to(root)),
                    "block": until(text, m.start(), HEADING),
                }
            )
    return out


def rows(root: Path, name: str) -> list[dict]:
    """The F-/D- rows of FINDINGS.md or DECISIONS.md, open first, then done: id, taken (struck), the cells, where."""
    out = []
    for f in (backlog_dir(root) / name, backlog_dir(root) / "done" / name):
        for m in ROW.finditer(read(f)):
            cells = [c.strip() for c in m.group(3).split("|")]
            out.append(
                {
                    "id": m.group(2),
                    "taken": bool(m.group(1)),
                    "cells": cells,
                    "done": f.parent.name == "done",
                    "file": str(f.relative_to(root)),
                }
            )
    return out


def open_findings(root: Path) -> list[dict]:
    return [r for r in rows(root, "FINDINGS.md") if not r["done"]]


def open_decisions(root: Path) -> list[dict]:
    return [r for r in rows(root, "DECISIONS.md") if not r["taken"] and not r["done"]]


def _pbi_line(i: dict) -> str:
    return f"{i['id']} · {i['title']} [{i['status']}] [{i['size']}]"


def _feature_line(ft: dict) -> str:
    return f"{ft['id']} · {ft['title']} [{ft['status']}]"


def _pbi_block(root: Path, wanted: str) -> str | None:
    i = next((i for i in items(root) if i["id"] == wanted), None)
    return f"{i['file']}\n{i['block']}" if i else None


def _feature_block(root: Path, wanted: str) -> str | None:
    ft = next((ft for ft in features(root) if ft["id"] == wanted), None)
    if ft is None:
        return None
    pbis = [_pbi_line(i) for i in items(root) if i["id"].startswith(wanted + "-")]
    return "\n".join([ft["file"], ft["block"], "PBIs:", *(pbis or ["none yet"])])


def _epic_block(root: Path, wanted: str) -> str | None:
    for f in epic_files(root):
        text = read(f)
        m = EPIC.search(text)
        if m and m.group(1) == wanted:
            own = [_feature_line(ft) for ft in features(root) if ft["id"].startswith(wanted + "-")]
            head = until(text, m.start(), re.compile(r"^#{2,3} ", re.MULTILINE))
            return "\n".join([str(f.relative_to(root)), head, "Features:", *(own or ["none yet"])])
    return None


def _row_line(root: Path, wanted: str) -> str | None:
    both = rows(root, "FINDINGS.md") + rows(root, "DECISIONS.md")
    r = next((r for r in both if r["id"] == wanted), None)
    return f"{r['file']}{' (taken)' if r['taken'] else ''}\n{r['id']} | " + " | ".join(r["cells"]) if r else None


def by_id(root: Path, wanted: str) -> str:
    """One PBI, feature, epic, finding or decision by its id."""
    for find in (_pbi_block, _feature_block, _epic_block, _row_line):
        found = find(root, wanted)
        if found:
            return found
    raise LookupError(f"{wanted} is not in the backlog")


def with_status(root: Path, status: str) -> str:
    """The features and PBIs with this status."""
    lines = [f"{_feature_line(ft)} (feature)" for ft in features(root) if ft["status"] == status]
    lines += [_pbi_line(i) for i in items(root) if i["status"] == status]
    return "\n".join(lines) or f"no items {status}"


def open_findings_lines(root: Path) -> str:
    lines = [f"{r['id']} → {r['cells'][-1]} · {r['cells'][1][:110]}" for r in open_findings(root)]
    return "\n".join(lines) or "no open findings"


def open_decisions_lines(root: Path) -> str:
    lines = [f"{r['id']} {r['cells'][0]} · recommendation: {r['cells'][-1]}" for r in open_decisions(root)]
    return "\n".join(lines) or "no open decisions"


OPEN = {"findings": open_findings_lines, "decisions": open_decisions_lines}  # backlog with open: what it lists


def backlog(root: Path, args: dict) -> str:
    """Exactly what is asked: one id, the features and PBIs with a status, or what is open."""
    if args.get("id"):
        return by_id(root, args["id"].strip().upper())
    if args.get("status"):
        return with_status(root, args["status"])
    listing = OPEN.get(str(args.get("open") or ""))
    if listing:
        return listing(root)
    raise ValueError("give an id, a status, or open=findings|decisions")


def write(path: Path, text: str) -> None:
    """All or nothing: a half-written backlog file is worse than none."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def cell(args: dict, key: str) -> str:
    value = " ".join(str(args.get(key) or "").split())
    if not value:
        raise ValueError(f"{key} is missing")
    if "|" in value:
        raise ValueError(f"{key} cannot hold a | (it would break the table)")
    return value


def next_id(prefix: str, ids: list[str]) -> str:
    numbers = [int(i.rsplit("-", 1)[1]) for i in ids]
    return f"{prefix}-{max(numbers, default=0) + 1:02d}"


def add_row(text: str, row: str, heading: str | None = None) -> str:
    """The row after the last line of the first table (after the heading, when one is given)."""
    lines = text.splitlines()
    start = next((n for n, line in enumerate(lines) if line.strip() == heading), None) if heading else 0
    if start is None:
        raise LookupError(f"no section {heading!r}")
    first = next((n for n in range(start, len(lines)) if lines[n].startswith("|")), None)
    if first is None:
        raise LookupError("no table to write into")
    last = first
    while last + 1 < len(lines) and lines[last + 1].startswith("|"):
        last += 1
    return "\n".join([*lines[: last + 1], row, *lines[last + 1 :]]) + "\n"


def finding(root: Path, args: dict) -> str:
    seen, observation, goes_to = cell(args, "seen"), cell(args, "observation"), cell(args, "goes_to")
    path = backlog_dir(root) / "FINDINGS.md"
    if not path.is_file():
        raise LookupError(f"{path.relative_to(root)} is missing")
    new = next_id("F", [r["id"] for r in rows(root, "FINDINGS.md")])
    write(path, add_row(path.read_text(), f"| {new} | {seen} | {observation} | {goes_to} |"))
    return f"{new} written to {path.relative_to(root)}"


def decision(root: Path, args: dict) -> str:
    path = backlog_dir(root) / "DECISIONS.md"
    if not path.is_file():
        raise LookupError(f"{path.relative_to(root)} is missing")
    text = path.read_text()
    if args.get("id"):
        wanted = args["id"].strip().upper()
        taken = cell(args, "decision")
        date = str(args.get("date") or datetime.date.today().isoformat()).strip()
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
            raise ValueError(f"date {date!r} is not YYYY-MM-DD")
        row = next((r for r in rows(root, "DECISIONS.md") if r["id"] == wanted), None)
        if row is None:
            raise LookupError(f"{wanted} is not in the backlog")
        if row["taken"] or row["done"]:
            raise ValueError(f"{wanted} is already taken")
        lines = [line for line in text.splitlines() if not re.match(rf"^\|\s*{re.escape(wanted)}\s*\|", line)]
        text = "\n".join(lines) + "\n"
        if "## Taken" not in text:
            text = text.rstrip("\n") + "\n\n## Taken\n\n| # | Decision | Date |\n|---|---|---|\n"
        write(path, add_row(text, f"| ~~{wanted}~~ | {taken} | {date} |", "## Taken"))
        return f"{wanted} taken, in {path.relative_to(root)}"
    question, options, recommendation = cell(args, "question"), cell(args, "options"), cell(args, "recommendation")
    new = next_id("D", [r["id"] for r in rows(root, "DECISIONS.md")])
    heading = "## Open — need the product owner" if "## Open — need the product owner" in text else None
    write(path, add_row(text, f"| {new} | {question} | {options} | {recommendation} |", heading))
    return f"{new} written to {path.relative_to(root)}"


def field(label: str, value: str) -> str:
    return textwrap.fill(value, width=120, initial_indent=f"{label:<11}", subsequent_indent=" " * 11)


def slug(title: str) -> str:
    words = re.sub(r"[^a-z0-9]+", " ", title.lower()).split()
    out = ""
    for w in words:
        if len(out) + len(w) + 1 > 40:
            break
        out = f"{out}-{w}" if out else w
    return out or "epic"


def epic(root: Path, args: dict) -> str:
    title, why = cell(args, "title"), cell(args, "why")
    if not backlog_dir(root).is_dir():
        raise LookupError(f"{backlog_dir(root).relative_to(root)} is missing")
    numbers = [int(m.group(1)) for f in epic_files(root) if (m := re.match(r"E(\d+)-", f.name))]
    new = f"E{max(numbers, default=0) + 1}"
    path = backlog_dir(root) / f"{new}-{slug(title)}.md"
    write(path, f"# {new} · {title}\n\n" + textwrap.fill(f"Why: {why}", width=120) + "\n")
    readme = backlog_dir(root) / "README.md"
    listed = [n for n, line in enumerate(read(readme).splitlines()) if line.startswith("| [E")]
    if listed:  # the README lists every epic: the new one goes under the last
        lines = readme.read_text().splitlines()
        lines.insert(listed[-1] + 1, f"| [{path.name}]({path.name}) | {title} |")
        write(readme, "\n".join(lines) + "\n")
    return f"{new} written to {path.relative_to(root)}" + (", listed in the README" if listed else "")


def open_epic(root: Path, epic_id: str) -> Path:
    files = sorted(backlog_dir(root).glob(f"{epic_id}-*.md"))
    if not files:
        raise LookupError(f"{epic_id} is not an open epic")
    return files[0]


def feature(root: Path, args: dict) -> str:
    epic_id = str(args.get("epic") or "").strip().upper()
    if not re.fullmatch(r"E\d+", epic_id):
        raise ValueError("give the epic (E<n>) the feature belongs to")
    path = open_epic(root, epic_id)
    title, why = cell(args, "title"), cell(args, "why")
    numbers = [int(ft["id"].rsplit("F", 1)[1]) for ft in features(root) if ft["id"].startswith(epic_id + "-F")]
    new = f"{epic_id}-F{max(numbers, default=0) + 1}"
    block = "\n".join([f"{f'## {new} · {title}':<88} [todo]", field("Why", why)])
    write(path, path.read_text().rstrip("\n") + "\n\n" + block + "\n")
    return f"{new} written to {path.relative_to(root)}"


def move(root: Path, wanted: str, status: str) -> str:
    if status == "done":
        raise ValueError("only the product owner accepts: done work moves to done/ when they approve")
    if status not in STATUSES:
        raise ValueError(f"status must be one of {', '.join(s for s in STATUSES if s != 'done')}")
    found = next((x for x in items(root) + features(root) if x["id"] == wanted), None)
    if found is None:
        raise LookupError(f"{wanted} is not in the backlog")
    if found["status"] == "done" or "/done/" in found["file"]:
        raise ValueError(f"{wanted} is done; it does not move back")
    path = root / found["file"]
    header = re.compile(rf"^(#{{2,3}} {re.escape(wanted)} · .+?\s+\[)(\w+)(\])", re.MULTILINE)
    write(path, header.sub(lambda m: m.group(1) + status + m.group(3), path.read_text(), count=1))
    return f"{wanted} [{found['status']}] → [{status}], in {found['file']}"


def item(root: Path, args: dict) -> str:
    if args.get("id"):
        return move(root, args["id"].strip().upper(), args.get("status") or "")
    feature_id = str(args.get("feature") or "").strip().upper()
    if not re.fullmatch(r"E\d+-F\d+", feature_id):
        raise ValueError(
            "a PBI belongs to a feature: give feature (E<n>-F<m>; create one with feature), "
            "or an id and a status to move one"
        )
    path = open_epic(root, feature_id.split("-")[0])
    text = path.read_text()
    heading = re.search(rf"^## {re.escape(feature_id)} · ", text, re.MULTILINE)
    if heading is None:
        raise LookupError(f"{feature_id} is not a feature of {path.relative_to(root)}")
    size = str(args.get("size") or "").strip().upper()
    if size not in SIZES:
        raise ValueError("size must be S, M or L (an XL item is split before it starts)")
    title = cell(args, "title")
    body = [
        field("Why", cell(args, "why")),
        field("What", cell(args, "what")),
        field("Done when", cell(args, "done_when")),
        field("Tests", cell(args, "tests")),
        field("Standards", cell(args, "standards")),
        field("Depends", " ".join(str(args.get("depends") or "—").split())),
    ]
    new = next_id(feature_id, [i["id"] for i in items(root) if i["id"].startswith(feature_id + "-")])
    block = "\n".join([f"{f'### {new} · {title}':<88} [todo] [{size}]", *body])
    nxt = re.compile(r"^#{1,2} ", re.MULTILINE).search(
        text, heading.end()
    )  # the feature ends where the next feature starts
    at = nxt.start() if nxt else len(text)
    write(path, text[:at].rstrip("\n") + "\n\n" + block + "\n" + ("\n" + text[at:] if nxt else ""))
    return f"{new} written to {path.relative_to(root)}"
