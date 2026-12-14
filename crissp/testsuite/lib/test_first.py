"""Test first, proven (E11-F10-13): coverage and approvals say a test is there, not that it came first. This judges
the changes between two commits, for Python (pytest) and TypeScript or JavaScript (vitest, jest):

1. Red first (red_first): every test case the changes add (a pytest function, a new parametrized value; a vitest or
   jest test or it, a new .each row) is run against the code as it was before: a temporary git worktree of the base
   commit, with only the new and changed files of the tests laid in. It must fail there; one that passes there tests
   nothing new, and is named.
2. A change has a test (structural): a function or component that is new or whose content changed, that no test
   reached before the change (the tests' imports, round about, read statically; for the frontend also
   lib/refactor_covered.tests_for in the base's worktree: tsconfig paths) and that no test case the changes add
   reaches, is named: pin it first (a new one: write its test first).
3. Tests apart from the code (structural): an existing test case whose expectations changed (its assertions, expected
   values, parametrized values) or a snapshot that changed, together with the code it reaches, is named, unless the
   product owner approved that content of the test (approvals.json, kind test, its path and sha256).

A pure move or rename (a function's content unchanged, wherever it went) is no change of behaviour. A project with no
tests at all, or a change without code or tests, gives []. Vitest and jest need the project's node_modules (linked into
the worktree, npx never installs); Playwright and Cypress files are end-to-end, not run here.

    structural(root, changes, base="HEAD")   rules 2 and 3, no test run: for the commit hook and crissp check
    red_first(root, base, runners=REAL)       rule 1, the changes from base to HEAD: for crissp check and the full run

Each line names the file, the test or function and what to do. Nothing is printed. Standard library only.
"""

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import approvals_file
import approved_tests
import gatekeep
import project
import refactor_covered
import test_first_cases as cases
import test_first_run as run
import test_first_tree as trees
import test_first_units as units
from test_first_run import REAL, RunError, Runners

SNAPSHOTS = "__snapshots__"


def _tests_for(tree: Path, rel: str) -> bool:
    try:
        return bool(refactor_covered.tests_for(tree, rel))
    except (LookupError, ValueError):
        return False


def covered_at_base(root: Path, base: str, rels: list[str]) -> set[str]:
    """The frontend files a test reached at the base, by refactor_covered (its worktree; none when it cannot tell)."""
    try:
        with trees.worktree(root, base) as tree:
            return {rel for rel in rels if _tests_for(tree, rel)}
    except trees.TreeError:
        return set()


@dataclass(frozen=True)
class Reach:
    """What else tells that a test reached a frontend file at the base (tests stand in for it)."""

    frontend: Callable[[Path, str, list[str]], set[str]] = covered_at_base


REACH = Reach()


@dataclass
class Seen:
    """The project before and after the changes, and the code files that changed."""

    root: Path
    base: str
    before: trees.Tree
    now: trees.Tree
    code: set[str] = field(default_factory=set)

    def covers(self, test: str) -> list[str]:
        return sorted(self.now.reached({test}) & self.code)


# --- rule 2: a change has a test ---


def _pin(c: units.Changed) -> str:
    if c.new:
        return f"{c.rel}::{c.name} is new and no test reaches it: write its test first, one that fails without it."
    return (
        f"{c.rel}::{c.name} changed and no test reached it before: pin it first (a test of what it did, green on the "
        "code before, in a commit of its own), then change it."
    )


def unpinned(seen: Seen, changed: list[units.Changed], added: set[str], reach: Reach) -> list[str]:
    """Each changed function no test reached before and no test the changes add reaches."""
    if not seen.now.tests():
        return []
    held = seen.before.reached(seen.before.tests()) | seen.now.reached(added)
    open_ = [c for c in changed if c.rel not in held]
    asked = sorted({c.rel for c in open_ if c.rel.endswith(units.FRONTEND) and c.rel in seen.before.texts})
    held |= reach.frontend(seen.root, seen.base, asked) if asked else set()
    return [_pin(c) for c in open_ if c.rel not in held]


# --- rule 3: tests apart from the code ---


def _apart(what: str, covers: list[str]) -> str:
    return (
        f"{what} changed together with the code it reaches ({', '.join(covers)}): change a test apart from the code "
        "(in a commit of its own, red against the code), or have the product owner approve its new content."
    )


def _expectations(rel: str, old: bytes, new: bytes, seen: Seen) -> list[str]:
    was, now = cases.cases(rel, units.text(old)), cases.cases(rel, units.text(new))
    altered = [name for name, case in was.items() if name in now and cases.altered(case, now[name])]
    covers = seen.covers(rel) if altered else []
    return [_apart(f"{rel}::{name}: its expectations", covers) for name in altered] if covers else []


def _snapshot(rel: str, seen: Seen) -> list[str]:
    parts = rel.split("/")
    if SNAPSHOTS not in parts[:-1]:
        return []
    test = "/".join([*parts[: parts.index(SNAPSHOTS)], parts[-1].removesuffix(".snap")])
    covers = seen.covers(test) if test in seen.now.texts else sorted(seen.code)
    return [_apart(f"{rel}: the snapshot", covers)] if covers else []


def _approved(held: list[dict], rel: str, new: bytes) -> bool:
    digest = approved_tests.digest(new)
    return any(a.get("kind") == "test" and a.get("path") == rel and a.get("sha256") == digest for a in held)


def apart(seen: Seen, changes) -> list[str]:
    """Each existing test whose expectations, or snapshot, changed together with the code it reaches."""
    if not seen.code:
        return []
    held = approvals_file.approvals(seen.root)
    out = []
    for rel, old, new in changes:
        if old is None or new is None or old == new or _approved(held, rel, new):
            continue
        out += _expectations(rel, old, new, seen) + _snapshot(rel, seen)
    return out


def _quality(root: Path) -> dict:
    return (project.load(root)["audit"] or {}).get("quality") or {}


def structural(root: Path, changes, base: str = "HEAD", reach: Reach = REACH) -> list[str]:
    """Rules 2 and 3 for these changes (file, its bytes at base or None, now or None); no test is run."""
    root = Path(root)
    changed = units.changed(changes, _quality(root))
    added = {a.rel for a in cases.added(changes)}
    touched = [rel for rel, old, new in changes if old != new and cases.side(rel)]
    if not changed and not touched:
        return []
    before = trees.Tree.at(root, base)
    seen = Seen(root, base, before, before.over(changes), {c.rel for c in changed})
    return unpinned(seen, changed, added, reach) + apart(seen, changes)


# --- rule 1: red first ---


@dataclass(frozen=True)
class Base:
    """The base's worktree, and where the project is."""

    root: Path
    tree: Path
    base: str

    def passes(self, where: str) -> str:
        return (
            f"{where} passes on the code before the change ({self.base}): it tests nothing new. Make it fail "
            "without the change (red first), or drop it."
        )

    def unrun(self, rel: str, why: object) -> str:
        return f"{rel}: its new tests could not be run against the code before ({self.base}): {why}"


@dataclass
class Group:
    """The new pytest cases of one folder: (case, node id) each, and the case ids there were (or why not)."""

    cwd: Path
    items: list = field(default_factory=list)
    before: set[str] | str = field(default_factory=set)


def _groups(tree: Path, added: list[cases.Added]) -> dict[Path, Group]:
    groups: dict[Path, Group] = {}
    for a in added:
        cwd = run.folder(tree, a.rel, run.INI)
        node = f"{(tree / a.rel).relative_to(cwd).as_posix()}::{a.name}"
        groups.setdefault(cwd, Group(cwd)).items.append((a, node))
    return groups


def _collected(group: Group, runners: Runners) -> None:
    extended = [node for a, node in group.items if a.extended]
    try:
        group.before = runners.collect(group.cwd, extended) if extended else set()
    except RunError as e:
        group.before = str(e)


def _new_passing(outcomes: dict[str, bool], a: cases.Added, node: str, before: set[str] | str) -> list[str]:
    """The case ids of a new test (or of the new values of a test) that passed."""
    ours = [k for k, ok in outcomes.items() if ok and run.belongs(k, [node])]
    return [k for k in ours if not (a.extended and k in before)]


def _python(ctx: Base, group: Group, runners: Runners) -> list[str]:
    files = sorted({a.rel for a, _ in group.items})
    try:
        if isinstance(group.before, str):
            raise RunError(group.before)
        outcomes = runners.pytest(group.cwd, [node for _, node in group.items])
    except RunError as e:
        return [ctx.unrun(rel, e) for rel in files]
    prefix = group.cwd.relative_to(ctx.tree).as_posix()
    hits = [k for a, node in group.items for k in _new_passing(outcomes, a, node, group.before)]
    return [ctx.passes(f"{prefix}/{k}".removeprefix("./")) for k in hits]


def _linked(ctx: Base, package: Path) -> str | None:
    """The project's node_modules linked into the worktree's package; why not, when the project has none."""
    rel = package.relative_to(ctx.tree)
    mine, theirs = package / "node_modules", ctx.root / rel / "node_modules"
    if mine.exists():
        return None
    if not theirs.is_dir():
        return f"no node_modules in {rel.as_posix()}: install the frontend's packages (npm ci) first"
    mine.symlink_to(theirs, target_is_directory=True)
    return None


def _read(path: Path) -> str:
    return path.read_text(errors="replace") if path.is_file() else ""


def _frontend(ctx: Base, a: cases.Added, runners: Runners) -> list[str]:
    package = run.folder(ctx.tree, a.rel, ("package.json",))
    kind = run.tool(_read(package / "package.json"), _read(ctx.tree / a.rel))
    if kind == "e2e":
        return []
    if kind is None:
        return [ctx.unrun(a.rel, "no vitest or jest in its package.json")]
    why = _linked(ctx, package)
    try:
        if why:
            raise RunError(why)
        passed = getattr(runners, kind)(
            package, (ctx.tree / a.rel).relative_to(package).as_posix(), run.pattern(a.name)
        )
    except RunError as e:
        return [ctx.unrun(a.rel, e)]
    return [ctx.passes(f"{a.rel}::{a.name}")] if passed else []


def _overlay(tree: Path, changes) -> None:
    """The new and changed files of the tests, laid into the base's worktree."""
    for rel, _, new in changes:
        if new is not None and cases.side(rel):
            (tree / rel).parent.mkdir(parents=True, exist_ok=True)
            (tree / rel).write_bytes(new)


def _proven(ctx: Base, changes, added: list[cases.Added], runners: Runners) -> list[str]:
    groups = _groups(ctx.tree, [a for a in added if a.rel.endswith(".py")])
    for group in groups.values():
        _collected(group, runners)  # the cases there were, before the new files of the tests are laid in
    _overlay(ctx.tree, changes)
    out = [line for group in groups.values() for line in _python(ctx, group, runners)]
    return out + [line for a in added if not a.rel.endswith(".py") for line in _frontend(ctx, a, runners)]


def red_first(root: Path, base: str, runners: Runners = REAL) -> list[str]:
    """Rule 1 for the changes from base to HEAD: each new test case that passes on the base's code."""
    root = Path(root)
    changes = gatekeep.since(root, base)
    added = cases.added(changes)
    if not added:
        return []
    try:
        with trees.worktree(root, base) as tree:
            return _proven(Base(root, tree, base), changes, added, runners)
    except trees.TreeError as e:
        return [f"the new tests could not be run against the code before ({base}): {e}"]
