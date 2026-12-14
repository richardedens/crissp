"""Test first, proven (E11-F10-13, E11-F11-02): coverage and approvals say a test is there, not that it came first.
This judges the changes between two commits, for Python (pytest) and TypeScript or JavaScript (vitest, jest):

1. Red first (red_first): every test case the changes add (a pytest function, a new parametrized value; a vitest or
   jest test or it, a new .each row) is run at HEAD and against the code as it was before, each in a temporary git
   worktree of its own (the base's with only the new and changed files of the tests laid in, never through a symlink
   out of it), by the test folder's own runner (lib/test_first_run.py runner_for: its venv, its node_modules). It must
   be green at HEAD and red at the base (lib/test_first_judge.py verdict); one green on both sides was never red, and
   one red at HEAD (a dependency missing) could not be run: both are named, never passed.
2. A change has a test (structural): a function or component that is new or whose content changed, that no test
   reached before the change (the tests' imports, round about, read statically; for the frontend also
   lib/refactor_covered.tests_for in the base's worktree: tsconfig paths), no test there was before and the change
   left alone reaches now, and no test case the changes add reaches, is named: pin it first (a new one: write its test
   first).
3. Tests apart from the code (structural): an existing test case whose expectations changed (its assertions, expected
   values, parametrized values) or a snapshot that changed, together with the code it reaches, is named, unless the
   product owner approved that content of the test (approvals.json, kind test, its path and sha256).

A pure move or rename (a function's content unchanged, wherever it went) is no change of behaviour. A project with no
tests at all, or a change without code or tests, gives []. Vitest and jest need the project's node_modules (linked into
the worktrees, never installed); Playwright and Cypress files are end-to-end, not run here.

    structural(root, changes, base="HEAD")   rules 2 and 3 over the changes as one commit, no test run: the commit hook
    pinned(root, changes, base)              rule 2 alone; crissp check judges rule 3 per commit of its range
                                             (lib/test_first_commits.py)
    seen_of(root, changes, base), apart(seen, changes)   the trees of the changes, and rule 3 over them
    red_first(root, base, runners=REAL)       rule 1, the changes from base to HEAD: for crissp check's run only
    verdict(at_head, at_base)                 rule 1's judgement of one case (lib/test_first_judge.py)

Each line names the file, the test or function and what to do; rules 1 and 2 as refusals of AI-SDLC-014 (lib/refusals.py).
Nothing is printed. Standard library only.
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
import test_first_judge as judge
import test_first_run as run
import test_first_tree as trees
import test_first_units as units
from refusals import refusal
from test_first_judge import verdict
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

    def kept(self) -> set[str]:
        """The tests there were before the change, unchanged by it: what they reach now was pinned first (a test
        written before its code, in a commit of its own, reaches the code that commit adds)."""
        return {t for t in self.before.tests() if self.now.texts.get(t) == self.before.texts[t]}


# --- rule 2: a change has a test ---


def _pin(c: units.Changed) -> str:
    where = f"{c.rel}::{c.name}"
    if c.new:
        return refusal(
            judge.RULE, where, "is new and no test reaches it", "Write its test first, one that fails without it"
        )
    return refusal(
        judge.RULE,
        where,
        "changed, and no test reached it before",
        "Pin it first (a test of what it did, green on the code before, in a commit of its own), then change it",
    )


def unpinned(seen: Seen, changed: list[units.Changed], added: set[str], reach: Reach) -> list[str]:
    """Each changed function no test reached before and no test the changes add reaches."""
    if not seen.now.tests():
        return []
    held = seen.before.reached(seen.before.tests()) | seen.now.reached(seen.kept() | added)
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


def seen_of(root: Path, changes, base: str) -> tuple[Seen, list[units.Changed]] | None:
    """The project before and after these changes and the functions they changed; None when they change no code and
    no test (nothing to judge)."""
    changed = units.changed(changes, _quality(root))
    touched = [rel for rel, old, new in changes if old != new and cases.side(rel)]
    if not changed and not touched:
        return None
    before = trees.Tree.at(root, base)
    return Seen(root, base, before, before.over(changes), {c.rel for c in changed}), changed


def _unpinned_in(seen: Seen, changed: list[units.Changed], changes, reach: Reach) -> list[str]:
    return unpinned(seen, changed, {a.rel for a in cases.added(changes)}, reach)


def pinned(root: Path, changes, base: str, reach: Reach = REACH) -> list[str]:
    """Rule 2 alone for these changes: each changed function no test reached before (lib/test_first_commits.py)."""
    made = seen_of(Path(root), changes, base)
    return _unpinned_in(*made, changes, reach) if made else []


def structural(root: Path, changes, base: str = "HEAD", reach: Reach = REACH) -> list[str]:
    """Rules 2 and 3 for these changes as one commit (file, its bytes at base or None, now or None); no test is run."""
    made = seen_of(Path(root), changes, base)
    if made is None:
        return []
    seen, changed = made
    return _unpinned_in(seen, changed, changes, reach) + apart(seen, changes)


# --- rule 1: red first ---

NOT_COLLECTED = "pytest collected none of its cases there (an import that fails: a dependency its venv lacks)"


@dataclass(frozen=True)
class Runs:
    """Where the new tests run: the project, HEAD's worktree and the base's, the lines against the base, and the
    project's configuration (its setup and steps, which name each folder's runner)."""

    root: Path
    head: Path
    tree: Path
    lines: judge.Lines
    conf: dict

    def runner(self, rel: str) -> run.Runner | str:
        return run.runner_for(self.root, rel, self.conf["setup"], self.conf["steps"])


@dataclass
class Group:
    """The new pytest cases of one folder and its runner: (case, node id) each, the case ids there were at the base
    (or why not), and what each run gave."""

    runner: run.Runner
    items: list = field(default_factory=list)
    before: set[str] | str = field(default_factory=set)
    head: dict[str, bool] = field(default_factory=dict)
    base: dict[str, bool] = field(default_factory=dict)

    def nodes(self) -> list[str]:
        return [node for _, node in self.items]

    def files(self) -> list[str]:
        return sorted({a.rel for a, _ in self.items})

    def where(self, case: str) -> str:
        return f"{self.runner.folder}/{case}".removeprefix("./")


def _groups(runs: Runs, added: list[cases.Added]) -> tuple[dict[str, Group], list[str]]:
    """The new pytest cases by the folder they run in; a line for each file no runner can run."""
    groups: dict[str, Group] = {}
    unrun: dict[str, str] = {}
    for a in added:
        runner = runs.runner(a.rel)
        if isinstance(runner, str):
            unrun.setdefault(a.rel, runs.lines.unrun(a.rel, runner))
            continue
        node = f"{(runs.root / a.rel).relative_to(runs.root / runner.folder).as_posix()}::{a.name}"
        groups.setdefault(runner.folder, Group(runner)).items.append((a, node))
    return groups, list(unrun.values())


def _collected(runs: Runs, group: Group, runners: Runners) -> None:
    extended = [node for a, node in group.items if a.extended]
    try:
        group.before = runners.collect(runs.tree / group.runner.folder, group.runner, extended) if extended else set()
    except RunError as e:
        group.before = str(e)


def _case(lines: judge.Lines, group: Group, item: tuple[cases.Added, str]) -> list[str]:
    """The lines of one new case (or the new values of a test): each id red at HEAD or green at both sides."""
    a, node = item
    ours = [k for k in group.head if run.belongs(k, [node])]
    if not ours:
        return [lines.said(group.where(node), judge.NOT_RUN, NOT_COLLECTED)]
    new = [k for k in ours if not (a.extended and k in group.before)]
    found = ((k, verdict(group.head[k], group.base.get(k, False))) for k in new)
    return [lines.said(group.where(k), outcome) for k, outcome in found if outcome]


def _python(runs: Runs, group: Group, runners: Runners) -> list[str]:
    try:
        group.head = runners.pytest(runs.head / group.runner.folder, group.runner, group.nodes())
        if isinstance(group.before, str):
            raise RunError(group.before)
        group.base = runners.pytest(runs.tree / group.runner.folder, group.runner, group.nodes())
    except RunError as e:
        return [runs.lines.unrun(rel, e) for rel in group.files()]
    return [line for item in group.items for line in _case(runs.lines, group, item)]


def _linked(runs: Runs, runner: run.Runner) -> None:
    """The project's node_modules (where its runner is) linked into both worktrees, so the tests find their packages;
    never installed."""
    modules = Path(runner.argv[0]).parents[1]  # <folder>/node_modules/.bin/<runner>
    rel = modules.relative_to(runs.root).as_posix()
    for tree in (runs.head, runs.tree):
        mine = tree / rel
        if mine.parent.is_dir() and trees.inside(tree, rel) and not mine.exists():
            mine.symlink_to(modules, target_is_directory=True)


def _frontend(runs: Runs, a: cases.Added, runners: Runners) -> list[str]:
    if run.kind_of(runs.root, a.rel) == "e2e":
        return []
    runner, where = runs.runner(a.rel), f"{a.rel}::{a.name}"
    if isinstance(runner, str):
        return [runs.lines.unrun(where, runner)]
    _linked(runs, runner)
    file = (runs.root / a.rel).relative_to(runs.root / runner.folder).as_posix()
    try:
        ran = getattr(runners, runner.kind)
        head, base = (ran(tree / runner.folder, runner, file, run.pattern(a.name)) for tree in (runs.head, runs.tree))
    except RunError as e:
        return [runs.lines.unrun(where, e)]
    outcome = verdict(head, base)
    return [runs.lines.said(where, outcome)] if outcome else []


def _tests(changes) -> list[tuple[str, bytes]]:
    """The new and changed files of the tests: what is laid into the base's worktree."""
    return [(rel, new) for rel, _, new in changes if new is not None and cases.side(rel)]


def _laid_in(runs: Runs, groups: dict[str, Group], laid: list[tuple[str, bytes]], runners: Runners) -> None:
    """The base's worktree made ready: the cases there were collected first, then the new files of the tests laid in
    (never one that resolves outside it)."""
    for group in groups.values():
        _collected(runs, group, runners)
    trees.lay(runs.tree, laid)


def _ran(runs: Runs, groups: dict[str, Group], frontend: list[cases.Added], runners: Runners) -> list[str]:
    """The lines of the runs at HEAD and at the base: each pytest folder's, then each vitest or jest case's."""
    out = [line for group in groups.values() for line in _python(runs, group, runners)]
    return out + [line for a in frontend for line in _frontend(runs, a, runners)]


def _proven(runs: Runs, changes, added: list[cases.Added], runners: Runners) -> list[str]:
    """Rule 1 over the new cases: a test file that would lead out of the base's worktree is named and not run; the
    others are run at HEAD and at the base."""
    laid = _tests(changes)
    refused = trees.outside(runs.tree, [rel for rel, _ in laid])
    kept = [a for a in added if a.rel not in refused]
    groups, out = _groups(runs, [a for a in kept if a.rel.endswith(".py")])
    _laid_in(runs, groups, laid, runners)
    frontend = [a for a in kept if not a.rel.endswith(".py")]
    return out + [runs.lines.outside(rel) for rel in sorted(refused)] + _ran(runs, groups, frontend, runners)


def red_first(root: Path, base: str, runners: Runners = REAL) -> list[str]:
    """Rule 1 for the changes from base to HEAD: each new test case that is not green at HEAD and red at the base, both
    run in a temporary worktree of their own by the test folder's own runner."""
    root = Path(root)
    changes = gatekeep.since(root, base)
    added = cases.added(changes)
    if not added:
        return []
    lines, conf = judge.Lines(base), project.load(root)
    try:
        with trees.worktree(root, "HEAD") as head, trees.worktree(root, base) as tree:
            return _proven(Runs(root, head, tree, lines, conf), changes, added, runners)
    except trees.TreeError as e:
        return [lines.unrun(rel, e) for rel in sorted({a.rel for a in added})]
