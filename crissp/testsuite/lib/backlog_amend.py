"""A PBI is amended only with the product owner's yes (E11-F11-07, AI-SDLC-016, TEST-ROLE-003). An agent proposes; the
product owner applies the proposal with crissp approve amendment (lib/approve_amendment.py), on crissp approve's route.

    propose(root, Proposal)          writes the proposal below the PBI (the PBI's own text stays as it is) and answers
                                     with the command for the product owner; refuses an unknown id, a field a PBI has
                                     not, an empty why and a done PBI
    parse(pbi_text)                  the proposals that wait in a PBI's block: [Amendment]
    changes(pbi_text, Amendment)     each field it changes: its label, the value now and the one proposed
    applied(pbi_text, Amendment, said)
                                     pure: the PBI with the proposed fields in, the old ones in a History line with the
                                     why and the yes (said.by, said.route), and the proposal gone
    snapshot(root)                   one read of the open epic files' bytes: what the question and the write use
    waiting(snapshot, pbi)           the PBIs with a proposal waiting in it (one, or every open one): [Waiting]
    write_applied(snapshot, waits, said)
                                     the one write after the yes: the shown amendments applied to the snapshot's
                                     text, and nothing when a file changed since
    held(root, args)                 the item tool's move to review, refused while a proposal of the PBI waits
    TOOLS, answer(root, args)        the crissp tool's amend: it only proposes
    handlers(item)                   the crissp tool's handlers: amend, and item held (around the tool's own)

A proposal is a quote below the PBI, so no backlog reader takes it for the PBI's own fields:

    > Amendment proposed 2026-12-14, waiting for crissp approve amendment E2-F1-01
    > Why        ten is enough
    > Done when  AC-1: the list shows the last ten orders.

Standard library only; the engine's own backlog format (crissp/tool/backlog_files.py: 11 columns for a field's label).
"""

import datetime
import os
import re
import textwrap
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

FIELDS = {"title": "Title", "what": "What", "done_when": "Done when", "tests": "Tests", "standards": "Standards"}
FIELDS |= {"size": "Size"}
KEYS = {label: key for key, label in FIELDS.items()} | {"Why": "why"}
IN_HEADING = ("Title", "Size")  # the fields the PBI's heading holds; the others are its field lines
BODY = ("Why", "What", "Done when", "Tests", "Standards", "Depends", "History")  # a PBI's field lines, in order
SIZES = ("S", "M", "L")
INDENT = 11  # the column a field's value starts in
WIDTH = 120
COMMAND = "crissp approve amendment"
PBI = re.compile(r"^### (?P<id>E\d+(?:-F\d+)?-\d+) · .+?\s\[(?P<status>todo|doing|review|done|parked)\]", re.MULTILINE)
HEAD = re.compile(r"^### (?P<id>\S+) · (?P<title>.+?)\s+\[(?P<status>\w+)\](?:\s+\[(?P<size>\w+)\])?\s*$")
HEADING = re.compile(r"^#{1,3} ", re.MULTILINE)
AMENDMENT = re.compile(
    rf"^> Amendment proposed (?P<date>\S+), waiting for {COMMAND} (?P<id>\S+)[ \t]*$"
    r"(?P<body>(?:\n(?!> Amendment proposed )>.*)*)",
    re.MULTILINE,
)
ENTRY = re.compile(r"\n(?=> ?\S)")  # where a quoted entry starts; its wrapped lines are indented
LABELLED = re.compile(rf"(?P<label>{'|'.join(KEYS)})\s+(?P<value>.+)")


@dataclass(frozen=True)
class Proposal:
    """What an agent proposes: the PBI's id, the fields to change ({key: new value}, keys of FIELDS), and why."""

    id: str
    fields: dict
    why: str


@dataclass
class Amendment:
    """A proposal as it waits below its PBI: the fields, why, the day it was proposed, and its own text there."""

    fields: dict = field(default_factory=dict)
    why: str = ""
    date: str = ""
    id: str = ""
    text: str = ""


@dataclass(frozen=True)
class Located:
    """A PBI in an epic file: its id and status (done in done/), the file, its text, and the PBI's block in it."""

    id: str
    status: str
    path: Path
    text: str
    start: int
    end: int

    @property
    def block(self) -> str:
        return self.text[self.start : self.end]


@dataclass(frozen=True)
class Change:
    """One field an amendment changes: its label, its value now ("" when the PBI lacks it) and the one proposed."""

    label: str
    old: str
    new: str


@dataclass(frozen=True)
class Waiting:
    """A PBI with proposals waiting: its id, its epic file (from the project's root), its block and the proposals."""

    id: str
    file: str
    block: str
    amendments: list


@dataclass(frozen=True)
class Snapshot:
    """The open epic files as one read saw them ({file from the project's root: its bytes}): what the question is built
    from, what a platform signs, and the only text an approved amendment is applied to."""

    root: Path
    files: dict


def backlog(root: Path) -> Path:
    return root / "crissp" / "backlog"


def _block_end(text: str, start: int) -> int:
    """A PBI's block ends where the next heading of level 1 to 3 starts."""
    nxt = HEADING.search(text, start + 1)
    return nxt.start() if nxt else len(text)


def _in_file(path: Path) -> list[Located]:
    return _in_text(path, path.read_text())


def _in_text(path: Path, text: str) -> list[Located]:
    """The PBIs of one epic file's text (path: where it is; in done/ every PBI is done)."""
    done = path.parent.name == "done"
    return [
        Located(m["id"], "done" if done else m["status"], path, text, m.start(), _block_end(text, m.start()))
        for m in PBI.finditer(text)
    ]


def pbis(root: Path) -> list[Located]:
    """Every PBI of the epic files, those in done/ too."""
    files = sorted(backlog(root).glob("E*.md")) + sorted((backlog(root) / "done").glob("E*.md"))
    return [pbi for path in files for pbi in _in_file(path)]


def locate(root: Path, pbi: str) -> Located | None:
    return next((found for found in pbis(root) if found.id == pbi), None)


def write(path: Path, text: str) -> None:
    """All or nothing, as the backlog's own writer: a half-written epic file is worse than none."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def _normal(text: object) -> str:
    return " ".join(str(text or "").split())


def _allowed(key: str, value: str) -> bool:
    return key in FIELDS and bool(value) and (key != "size" or value in SIZES)


def _checked(proposal: Proposal) -> Proposal:
    """The proposal with its words made one line each; ValueError for a field a PBI has not, or an empty why."""
    fields = {key: _normal(value) for key, value in proposal.fields.items()}
    wrong = [key for key, value in fields.items() if not _allowed(key, value)]
    if wrong:
        raise ValueError(
            f"{', '.join(wrong)}: not a field a PBI has, or an empty one (a PBI has {', '.join(FIELDS)}; size is S, M "
            "or L)"
        )
    why = _normal(proposal.why)
    if not why or not fields:
        raise ValueError("why is missing, or nothing changes: an amendment says what changes in the PBI and why")
    return Proposal(id=_normal(proposal.id).upper(), fields=fields, why=why)


def _quoted(label: str, value: str) -> str:
    return textwrap.fill(value, width=WIDTH, initial_indent=f"> {label:<{INDENT}}", subsequent_indent=">" + " " * 12)


def _quote(proposal: Proposal, date: str) -> str:
    lines = [f"> Amendment proposed {date}, waiting for {COMMAND} {proposal.id}", _quoted("Why", proposal.why)]
    return "\n".join(lines + [_quoted(FIELDS[key], value) for key, value in proposal.fields.items()])


def propose(root: Path, proposal: Proposal) -> str:
    """Write the proposal below its PBI, leaving the PBI's own text as it is; answer with the product owner's command."""
    proposal = _checked(proposal)
    found = locate(root, proposal.id)
    if found is None:
        raise LookupError(f"{proposal.id} is not a PBI of the backlog")
    if found.status == "done":
        raise ValueError(f"{proposal.id} is done: only open work is amended")
    rest = found.text[found.end :]
    quote = _quote(proposal, datetime.date.today().isoformat())
    own = found.text[: found.start] + found.block.rstrip("\n")
    write(found.path, own + "\n\n" + quote + "\n" + ("\n" if rest else "") + rest)
    return (
        f"The amendment of {proposal.id} is proposed in {found.path.relative_to(root)}: it waits for the product "
        f"owner, who applies it with {COMMAND} {proposal.id}. The PBI is as it was until then."
    )


def _joined(entry: str) -> str:
    """A quoted entry's words on one line, without the quote marks."""
    return " ".join(line[1:].strip() for line in entry.splitlines())


def _amendment(found: re.Match) -> Amendment:
    entries = [LABELLED.fullmatch(_joined(entry)) for entry in ENTRY.split(found["body"])]
    said = {KEYS[e["label"]]: _normal(e["value"]) for e in entries if e}
    why = said.pop("why", "")
    return Amendment(fields=said, why=why, date=found["date"], id=found["id"], text=found.group(0))


def parse(text: str) -> list[Amendment]:
    """The proposals waiting in a PBI's block (its heading up to the next heading of level 1 to 3)."""
    return [_amendment(found) for found in AMENDMENT.finditer(text)]


def _span(lines: list[str], label: str) -> tuple[int, int] | None:
    """Where the last field line of this label is, with the indented lines it wraps onto; None when the PBI lacks it."""
    starts = [n for n, line in enumerate(lines) if line[:INDENT].rstrip() == label]
    if not starts:
        return None
    end = next((n for n in range(starts[-1] + 1, len(lines)) if not lines[n].startswith(" " * INDENT)), len(lines))
    return starts[-1], end


def _value(lines: list[str], label: str) -> str:
    span = _span(lines, label)
    return _normal(" ".join(lines[span[0] : span[1]])[len(label) :]) if span else ""


def _old(lines: list[str], key: str) -> str:
    if FIELDS[key] in IN_HEADING:
        return HEAD.match(lines[0])[key] or ""
    return _value(lines, FIELDS[key])


def changes(pbi_text: str, amendment: Amendment) -> list[Change]:
    lines = pbi_text.splitlines()
    return [Change(FIELDS[key], _old(lines, key), new) for key, new in amendment.fields.items()]


def _field(label: str, value: str) -> list[str]:
    wrapped = textwrap.fill(value, width=WIDTH, initial_indent=f"{label:<{INDENT}}", subsequent_indent=" " * INDENT)
    return wrapped.split("\n")


def _insert_at(lines: list[str], label: str) -> int:
    """Below the last field line that comes before this label in a PBI (or is one of it), else below the heading."""
    earlier = BODY[: BODY.index(label) + 1]
    return max((span[1] for name in earlier if (span := _span(lines, name))), default=1)


def _with_field(lines: list[str], label: str, value: str) -> list[str]:
    span = _span(lines, label)
    if span is None:
        at = _insert_at(lines, label)
        return lines[:at] + _field(label, value) + lines[at:]
    return lines[: span[0]] + _field(label, value) + lines[span[1] :]


def _heading(line: str, change: Change) -> str:
    head = HEAD.match(line)
    parts = {"title": head["title"], "size": head["size"] or ""} | {change.label.lower(): change.new}
    size = f" [{parts['size']}]" if parts["size"] else ""
    return f"{f'### {head["id"]} · {parts["title"]}':<88} [{head['status']}]{size}"


def _put(lines: list[str], change: Change) -> list[str]:
    if change.label in IN_HEADING:
        return [_heading(lines[0], change), *lines[1:]]
    return _with_field(lines, change.label, change.new)


def _history(found: list[Change], amendment: Amendment, said) -> str:
    was = "; ".join(f"{c.label} was: {c.old}" if c.old else f"{c.label} added" for c in found)
    return f"{said.at[:10]} amended. {was}. Why: {amendment.why}. Yes: {said.by} ({said.route})"


def applied(pbi_text: str, amendment: Amendment, said) -> str:
    """The PBI with the amendment in (said: the product owner's yes, its by and route); pure, it writes nothing."""
    found = changes(pbi_text, amendment)
    tail = pbi_text[len(pbi_text.rstrip("\n")) :]
    lines = re.sub(r"\n{3,}", "\n\n", pbi_text.replace(amendment.text, "", 1).rstrip("\n")).split("\n")
    for change in found:
        lines = _put(lines, change)
    at = _insert_at(lines, "History")
    lines = lines[:at] + _field("History", _history(found, amendment, said)) + lines[at:]
    return "\n".join(lines) + tail


def snapshot(root: Path) -> Snapshot:
    """One read of every open epic file's bytes."""
    paths = sorted(backlog(root).glob("E*.md"))
    return Snapshot(root, {str(path.relative_to(root)): path.read_bytes() for path in paths})


def _snapshot_pbis(snap: Snapshot) -> list[Located]:
    return [one for rel, data in snap.files.items() for one in _in_text(snap.root / rel, data.decode())]


def waiting(snap: Snapshot, pbi: str = "") -> list[Waiting]:
    """The PBIs of the snapshot with a proposal waiting: the one named (LookupError when it has no such open PBI), else
    every one."""
    found = _snapshot_pbis(snap)
    if pbi:
        found = [one for one in found if one.id == pbi]
        if not found:
            raise LookupError(f"{pbi} is not an open PBI of the backlog")
    rel = {one.id: str(one.path.relative_to(snap.root)) for one in found}
    return [Waiting(one.id, rel[one.id], one.block, parse(one.block)) for one in found if parse(one.block)]


def _changed(snap: Snapshot) -> list[str]:
    """The files whose bytes are no longer the snapshot's."""
    return [rel for rel, data in snap.files.items() if (snap.root / rel).read_bytes() != data]


def _applied_text(text: str, path: Path, waits: list[Waiting], said) -> str:
    """Pure: an epic file's text with exactly the shown amendments of these PBIs applied (matched by their quote text,
    so nothing else that waits goes in); the PBIs from the last up, so the earlier ones keep their place."""
    shown = {w.id: w.amendments for w in waits}
    for one in sorted(_in_text(path, text), key=lambda found: found.start, reverse=True):
        block = one.block
        for amendment in shown.get(one.id, []):
            block = applied(block, amendment, said)
        text = text[: one.start] + block + text[one.end :]
    return text


def write_applied(snap: Snapshot, waits: list[Waiting], said) -> list[str]:
    """The one write after the product owner's yes: the amendments the question showed, applied to the snapshot's
    text it was built from. ValueError, and nothing written, when a file changed since. What it did, per PBI."""
    changed = _changed(snap)
    if changed:
        raise ValueError(f"{', '.join(changed)} changed since the question: ask again")
    for rel in sorted({w.file for w in waits}):
        here = [w for w in waits if w.file == rel]
        write(snap.root / rel, _applied_text(snap.files[rel].decode(), snap.root / rel, here, said))
    return [f"amended {w.id} in {w.file}: yes by {said.by} ({said.route})" for w in waits]


def held(root: Path, args: dict) -> None:
    """The item tool's move to review, refused while a proposal of the PBI waits for the product owner."""
    pbi = _normal(args.get("id")).upper()
    found = locate(root, pbi) if args.get("status") == "review" else None
    if found and parse(found.block):
        raise ValueError(f"{pbi} has an amendment waiting for the product owner: {COMMAND} {pbi} first, then review")


def handlers(item: Callable[[Path, dict], str]) -> dict[str, Callable[[Path, dict], str]]:
    """The crissp tool's handlers: amend, and the item tool (item) held from review while an amendment waits."""

    def held_item(root: Path, args: dict) -> str:
        held(root, args)
        return item(root, args)

    return {"amend": answer, "item": held_item}


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


TOOLS = [
    {
        "name": "amend",
        "description": "Propose a change to a PBI (backlog item) the product owner approved: its title, what (the "
        "design), done_when (the criteria), tests, standards or size, and why. It only proposes: the proposal is "
        f"written below the PBI, the PBI stays as it is, and only the product owner applies it with {COMMAND} <id> "
        "(their yes on crissp approve's route). Until then the PBI does not move to review. Never a done PBI.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["id", "why"],
            "properties": {
                "id": _text("E<n>-F<m>-<nn>: the PBI to amend"),
                "why": _text("why the PBI changes (the design changed, a criterion was wrong)"),
                "title": _text("the new title"),
                "what": _text("the new What: the design"),
                "done_when": _text("the new acceptance criteria, observable and testable"),
                "tests": _text("the new tests that prove it"),
                "standards": _text("the new rules of the engineering standard that apply; — when none"),
                "size": {"type": "string", "enum": list(SIZES), "description": "the new size"},
            },
        },
    }
]


def answer(root: Path, args: dict) -> str:
    """The amend tool: a proposal only (every argument but id and why is a field to change)."""
    fields = {key: value for key, value in args.items() if key not in ("id", "why")}
    return propose(root, Proposal(id=_normal(args.get("id")), fields=fields, why=_normal(args.get("why"))))
