"""The engineering standard, loaded per item (E12-F1-02, D-08): each PBI names the rules that apply in its Standards line,
and crissp gives the agent exactly those, never the whole standard (252 rules, 1,600 lines).

    rules(root)                 every rule of crissp/standards/NN-*.md: Rule(id, level, text, chapter), in order
    select(rules, refs)         the rules a Standards line names (an ID MT-DB-002, a family API-SEC-*, a chapter 07 or
                                07-multi-tenancy; "—" for none), and the refs that name nothing
    of_item(root, item_id)      an item's Standards line from the backlog, or None (none, or no such item)
    render(rules)               one line per rule: [ID] LEVEL text (chapter)
    within(rules, budget)       as many rendered rules as fit in budget characters, and how many did not
    for_item(root, item_id)     what the crissp tool standards answers for an item
    for_refs(root, refs)        ... and for refs

Standard library only.
"""

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path

FOLDER = "crissp/standards"
RULE = re.compile(r"^- \*\*\[([A-Z][A-Z0-9-]*)\] (MUST NOT|MUST|SHOULD|MAY)\*\*\s*(.*)$")
NONE = {"", "—", "-", "none"}
CHAPTER = re.compile(r"^\d{2}(?:-[a-z0-9-]+)?$")
FIELD = "Standards  "
TOOL = {
    "name": "standards",
    "description": "Exactly the rules of the engineering standard (crissp/standards) a PBI names in its Standards line "
    "(item), or the refs asked (IDs MT-DB-002, families API-SEC-*, chapters 07): load these instead of reading the "
    "standard's files, before building the item.",
    "inputSchema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "item": {"type": "string", "description": "a PBI: E<n>-F<m>-<nn>"},
            "refs": {"type": "string", "description": "rule IDs, families or chapters, comma-separated"},
        },
    },
}
INDENT = " " * 11


@dataclass(frozen=True)
class Rule:
    id: str
    level: str
    text: str
    chapter: str


def _prose(lines: list[str]) -> list[str]:
    """A chapter's lines outside its code blocks (an example there is no rule); a fence ends the rule before it."""
    out, code = [], False
    for line in lines:
        if line.lstrip().startswith("```"):
            code = not code
            out.append("")
        elif not code:
            out.append(line)
    return out


def _chapter_rules(path: Path) -> list[Rule]:
    """The rules of one chapter: a rule's text runs on over its indented lines."""
    found, current = [], None
    for line in _prose(path.read_text().splitlines()):
        start = RULE.match(line)
        if start:
            current = [start.group(1), start.group(2), [start.group(3)]]
            found.append(current)
        elif current and line.startswith("  ") and line.strip():
            current[2].append(line.strip())
        else:
            current = None
    return [Rule(rid, level, " ".join(" ".join(text).split()), path.stem) for rid, level, text in found]


def rules(root: Path) -> list[Rule]:
    folder = Path(root) / FOLDER
    chapters = sorted(folder.glob("[0-9][0-9]-*.md")) if folder.is_dir() else []
    return [rule for chapter in chapters for rule in _chapter_rules(chapter)]


def _matches(rule: Rule, ref: str) -> bool:
    if CHAPTER.match(ref.lower()):
        return rule.chapter == ref.lower() or rule.chapter.startswith(ref.lower() + "-")
    return fnmatch.fnmatchcase(rule.id, ref.upper())


def select(all_rules: list[Rule], refs: str) -> tuple[list[Rule], list[str]]:
    """The rules the refs name, in the standard's order, and the refs that name none."""
    wanted = [ref for ref in re.split(r"[,;\s]+", refs or "") if ref not in NONE]
    unknown = [ref for ref in wanted if not any(_matches(rule, ref) for rule in all_rules)]
    return [rule for rule in all_rules if any(_matches(rule, ref) for ref in wanted)], unknown


def _item_block(root: Path, item_id: str) -> list[str] | None:
    """The lines of one PBI in the backlog (its heading to the next heading), or None."""
    heading = re.compile(rf"^### {re.escape(item_id.upper())} · ")
    backlog = Path(root) / "crissp/backlog"
    for path in sorted(backlog.glob("E*.md")) + sorted((backlog / "done").glob("E*.md")):
        lines = path.read_text().splitlines()
        at = next((n for n, line in enumerate(lines) if heading.match(line)), None)
        if at is not None:
            end = next((n for n in range(at + 1, len(lines)) if lines[n].startswith("#")), len(lines))
            return lines[at:end]
    return None


def of_item(root: Path, item_id: str) -> str | None:
    block = _item_block(root, item_id) or []
    at = next((n for n, line in enumerate(block) if line.startswith(FIELD)), None)
    if at is None:
        return None
    parts = [block[at][len(FIELD) :]]
    for line in block[at + 1 :]:
        if not line.startswith(INDENT):
            break
        parts.append(line.strip())
    return " ".join(" ".join(parts).split())


def render(found: list[Rule]) -> str:
    return "\n".join(f"[{r.id}] {r.level} {r.text} ({r.chapter})" for r in found)


def within(found: list[Rule], budget: int) -> tuple[str, int]:
    lines, used = [], 0
    for line in render(found).splitlines():
        if used + len(line) + 1 > budget + 1:
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines), len(found) - len(lines)


def for_refs(root: Path, refs: str, *, who: str = "") -> str:
    all_rules = rules(root)
    if not all_rules:
        return f"This project has no engineering standard ({FOLDER}); crissp repair --yes lays it down."
    found, unknown = select(all_rules, refs)
    head = f"{who}{len(found)} rule{'s' if len(found) != 1 else ''} of the standard ({FOLDER})"
    said = [f"{head}:", render(found)] if found else [f"{head}."]
    if unknown:
        said.append(f"Not in the standard: {', '.join(unknown)}.")
    return "\n".join(said)


def for_item(root: Path, item_id: str) -> str:
    item_id = item_id.strip().upper()
    if _item_block(root, item_id) is None:
        return f"{item_id} is not in the backlog."
    refs = of_item(root, item_id)
    if refs is None:
        return f"{item_id} names no standards (planned before D-08): ask the standards tool with refs instead."
    return for_refs(root, refs, who=f"{item_id}: ")


def answer(root: Path, args: dict) -> str:
    """The crissp tool standards: an item's rules, or the refs asked."""
    if args.get("item"):
        return for_item(root, str(args["item"]))
    if args.get("refs"):
        return for_refs(root, str(args["refs"]))
    raise ValueError("give item (a PBI: E<n>-F<m>-<nn>) or refs (rule IDs, families such as API-SEC-*, chapters)")


def check_refs(root: Path, refs: str) -> None:
    """A new PBI's Standards line names only what the standard has (the item tool refuses the rest)."""
    unknown = select(rules(root), refs)[1]
    if unknown:
        raise ValueError(
            f"standards names what is not in the standard: {', '.join(unknown)} (the standards tool with refs shows "
            "what it has)"
        )
