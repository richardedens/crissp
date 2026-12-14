"""The one PBI format (E11-F12-02, D-16): how a PBI (backlog item) stands in an epic file, read and written by the
backlog's writer (backlog_files.py beside this file), by amend (lib/backlog_amend.py) and by every reader of a PBI's
fields. Pure: it reads and writes no file.

    BODY, INDENT, WIDTH          a PBI's field labels in order (no colon), the column a value starts in, the width
    HEADING                      the one PBI heading (### E8-F1-01 · title [status] [size]; parked and old ids too)
    SIZES, CODERS                the sizes a PBI has, the coders who build it (backend, frontend or both)
    AMENDABLE                    what amend may change: key -> Amendable(label, description, enum)
    RENDER                       a field's lines by label, when it is not filled text (the default)
    field_lines(label, value)    -> list[str]: one field, its label padded and its value wrapped under it
    span(lines, label)           -> (start, end) or None: where the last field of this label is in a PBI's lines
    value(lines, label)          -> str: that field's value on one line ("" when the PBI lacks it)
    with_field(lines, label, v)  -> lines: the field replaced, or put in where BODY orders it
    appended(lines, label, v)    -> lines: one more entry, after the last line of that label (History)
    criteria(done_when)          -> list[Criterion]: the numbered criteria (AC-1: …), [] when not numbered; never raises
    unnumbered(done_when)        -> str or None: why the criteria are not numbered
    checked(fields)              -> None, or ValueError: the refusals of a new PBI (numbered criteria, a coder)
    block(pbi_id, title, size, fields)
                                 -> str: a new PBI's text, with its coder and Stage todo

Standard library only.
"""

import re
import textwrap
from collections.abc import Callable, Mapping
from types import MappingProxyType
from typing import NamedTuple

BODY = ("Why", "What", "Design", "Done when", "Tests", "Standards", "Depends", "Coder", "Stage", "History")
INDENT = 11  # the column a field's value starts in
WIDTH = 120
HEADING = re.compile(
    r"^### (?P<id>E\d+(?:-F\d+)?-\d+) · (?P<title>.+?)\s+\[(?P<status>todo|doing|review|done|parked)\]"
    r"(?:\s+\[(?P<size>\w+)\])?",
    re.MULTILINE,
)
SIZES = ("S", "M", "L")
CODERS = ("backend", "frontend", "both")
EXAMPLE = "AC-1: … AC-2: …"  # how numbered criteria look
MARK = re.compile(r"(?<!\S)AC-(\d{1,9}):")  # where a criterion starts


class Amendable(NamedTuple):
    """A field amend may change: its label in the PBI, what its new value is, and the values it may take (() any)."""

    label: str
    description: str
    enum: tuple = ()


AMENDABLE = MappingProxyType(
    {
        "title": Amendable("Title", "the new title"),
        "what": Amendable("What", "the new What: what is built"),
        "design": Amendable("Design", "the new Design: the units, what each owns, its layer and its tests"),
        "done_when": Amendable("Done when", f"the new acceptance criteria, numbered ({EXAMPLE}), observable, testable"),
        "tests": Amendable("Tests", "the new tests that prove it"),
        "standards": Amendable("Standards", "the new rules of the engineering standard that apply; — when none"),
        "size": Amendable("Size", "the new size", SIZES),
        "coder": Amendable("Coder", "the new coder who builds it", CODERS),
    }
)
# a field's lines by label, for a field that is not filled text (E11-F11-03 adds the Design's)
RENDER: Mapping[str, Callable[[str, str], list[str]]] = MappingProxyType({})


class Criterion(NamedTuple):
    """One numbered acceptance criterion: its id (AC-2), its number and its text."""

    id: str
    number: int
    text: str


def _filled(label: str, value: str) -> list[str]:
    """Filled text: never split inside a word or at a hyphen (a rule id such as AI-SDLC-014 stays whole, F-231)."""
    wrapped = textwrap.fill(
        value,
        width=WIDTH,
        initial_indent=f"{label:<{INDENT}}",
        subsequent_indent=" " * INDENT,
        break_on_hyphens=False,
        break_long_words=False,
    )
    return wrapped.split("\n")


def field_lines(label: str, value: str) -> list[str]:
    return RENDER.get(label, _filled)(label, value)


def _normal(text: object) -> str:
    return " ".join(str(text or "").split())


def span(lines: list[str], label: str) -> tuple[int, int] | None:
    """Where the last field line of this label is, with the indented lines it wraps onto; None when the PBI lacks it."""
    starts = [n for n, line in enumerate(lines) if line[:INDENT].rstrip() == label]
    if not starts:
        return None
    end = next((n for n in range(starts[-1] + 1, len(lines)) if not lines[n].startswith(" " * INDENT)), len(lines))
    return starts[-1], end


def value(lines: list[str], label: str) -> str:
    found = span(lines, label)
    return _normal(" ".join(lines[found[0] : found[1]])[len(label) :]) if found else ""


def _after(lines: list[str], label: str) -> int:
    """Below the last field line that comes before this label in BODY (or is one of it), else below the heading."""
    earlier = BODY[: BODY.index(label) + 1]
    return max((found[1] for name in earlier if (found := span(lines, name))), default=1)


def appended(lines: list[str], label: str, text: str) -> list[str]:
    at = _after(lines, label)
    return lines[:at] + field_lines(label, text) + lines[at:]


def with_field(lines: list[str], label: str, text: str) -> list[str]:
    found = span(lines, label)
    if found is None:
        return appended(lines, label, text)
    return lines[: found[0]] + field_lines(label, text) + lines[found[1] :]


def _parts(done_when: object) -> tuple[str, list[tuple[int, str]]]:
    """The text before the first criterion, and each criterion's number and text, whitespace made one space."""
    flat = _normal(done_when)
    marks = list(MARK.finditer(flat))
    if not marks:
        return flat, []
    ends = [*(mark.start() for mark in marks[1:]), len(flat)]
    found = [(int(mark[1]), flat[mark.end() : end].strip()) for mark, end in zip(marks, ends, strict=True)]
    return flat[: marks[0].start()].strip(), found


def _out_of_order(due: int, number: int) -> str:
    if number < due:
        return f"AC-{number} is there twice"
    if due == 1:
        return f"they start at AC-{number}, not at AC-1"
    return f"AC-{due} is missing: AC-{number} follows AC-{due - 1}"


def unnumbered(done_when: object) -> str | None:
    """Why the criteria are not numbered AC-1, AC-2, … in order, each with its text; None when they are."""
    head, parts = _parts(done_when)
    if not parts:
        return "the criteria are not numbered" if head else "there are no criteria"
    if head:
        return "there is text before AC-1"
    for due, (number, text) in enumerate(parts, 1):
        if number != due:
            return _out_of_order(due, number)
        if not text:
            return f"AC-{number} is empty"
    return None


def criteria(done_when: object) -> list[Criterion]:
    """The numbered criteria in order, wrapped lines rejoined; [] when they are not numbered."""
    if unnumbered(done_when):
        return []
    return [Criterion(f"AC-{number}", number, text) for number, text in _parts(done_when)[1]]


def checked(fields: Mapping) -> None:
    """A new PBI's refusals: criteria that are not numbered, and a coder that is not one of CODERS."""
    reason = unnumbered(fields.get("done_when"))
    if reason:
        raise ValueError(
            f"TEST-TRACE-001: done_when: {reason}. Number the criteria as {EXAMPLE}, each observable and testable."
        )
    if fields.get("coder") not in CODERS:
        three = f"{', '.join(CODERS[:-1])} or {CODERS[-1]}"
        raise ValueError(f"AI-SDLC-001: coder: {fields.get('coder')!r} is not a coder. Give {three}: who builds it.")


def _key(label: str) -> str:
    return label.lower().replace(" ", "_")


def block(pbi_id: str, title: str, size: str, fields: Mapping) -> str:
    """A new PBI: its heading at todo, its fields in BODY order (an empty one left out), its coder and Stage todo."""
    given = dict(fields) | {"stage": "todo"}
    body = [line for label in BODY if (text := _normal(given.get(_key(label)))) for line in field_lines(label, text)]
    return "\n".join([f"{f'### {pbi_id} · {title}':<88} [todo] [{size}]", *body])
