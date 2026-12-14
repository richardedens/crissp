"""crissp/check.sh and crissp/check-all.sh: test what changed since the last green state, or everything.

    python3 crissp/testsuite/lib/check.py changed [--plan]   crissp/check.sh: the plan (lib/impact.py), and without
                                                             --plan run it; on green the release certificate moves to
                                                             this commit (deploy.sh asks for that)
    python3 crissp/testsuite/lib/check.py all                crissp/check-all.sh: the full run (every step), the
                                                             certificate (lib/release.py)

Exit codes: 0 green · 1 red (or setup could not install) · 2 refused (no commit, uncommitted changes, no full run yet,
not a git checkout) · 3 the changes touch shared ground: run crissp/check-all.sh · 4 another run holds the lock.

crissp/check.sh says what the commit's rules refuse since the last green commit (lib/commit_rules.py, the table the
commit hook runs); its run also runs every test the changes add, at HEAD and before them (lib/test_first.py red_first,
E11-F11-02), and is red on one that was never red or could not be run. --plan runs no test.

Commit first: both test what is committed (that is what gets deployed), and F-179 on a fresh checkout of the commit
(lib/clean.py; on CI in place): what an agent left in the working tree counts for nothing. One run at a time: a lock in
crissp/testsuite/results/.run.lock (the plan only reads, it takes none). Without git there are no commits to compare:
check.sh says so and stops; check-all.sh still runs every step for proof, but writes no certificate.
"""

import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clean  # F-179: only a clean checkout of the commit is graded
import commit_rules  # E11-F11-02: the one table of the commit's rules, as the commit hook runs it
import guards
import impact
import project
import release
import test_first  # E11-F11-02: red first, proven (the run only)
import workers

ENGINE = Path(__file__).resolve().parent
touch = commit_rules.touch  # E11-F2-01: the judge of each changed function (its lizard is what tests stand in for)

GENERATED = ":(exclude)crissp/testsuite/coverage-baseline.json"
NOT_GIT = (
    "Not a git checkout: crissp/check.sh tests what changed since the last green commit, and there are no commits "
    "here. Run git init and commit (crissp/check-all.sh runs every step without one, for proof)."
)
GREEN = "Green: crissp/deploy.sh may go."


def git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=False)


def is_checkout(root: Path) -> bool:
    top = git(root, "rev-parse", "--show-toplevel")
    return top.returncode == 0 and Path(top.stdout.strip()).resolve() == root.resolve()


def uncommitted(root: Path) -> list[str]:
    return git(root, "status", "--short", "--untracked-files=no", "--", ".", GENERATED).stdout.splitlines()


class Lock:
    """One run at a time: two runs share crissp/testsuite/results and would break each other."""

    def __init__(self, results: Path, what: str) -> None:
        self.path, self.what = results / ".run.lock", what

    def take(self) -> str | None:
        """None when this run holds the lock now, or why not."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.path.mkdir()
        except FileExistsError:
            pid = (self.path / "pid").read_text().strip() if (self.path / "pid").is_file() else ""
            if pid.isdigit() and _alive(int(pid)):
                what = (self.path / "what").read_text().strip() if (self.path / "what").is_file() else "a run"
                since = (self.path / "since").read_text().strip() if (self.path / "since").is_file() else "?"
                return f"A run is already in progress ({what}, started {since}). Wait for it, or stop it first."
            # left behind by a run that was killed
        (self.path / "pid").write_text(str(os.getpid()))
        (self.path / "what").write_text(self.what)
        (self.path / "since").write_text(time.strftime("%H:%M"))
        return None

    def free(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


SCRIPTS = ENGINE.parent  # setup.sh and run.sh: the testsuite's own scripts, next to this engine


def script(name: str) -> str:
    return str(SCRIPTS / name)


def spread(conf: dict, keys: list[str], root: Path, env: dict) -> list[str]:
    """E1-F1-02: per parallel step of the plan, how many workers this machine gives it and why (the machine is only
    asked when there is one)."""
    steps = [s for s in conf["steps"] if s["key"] in keys and s["parallel"]]
    found = workers.machine() if steps else None
    out = []
    for s in steps:
        n, why = workers.count(found, s["memory_mb"], workers.test_files(root, s["tests"]), env)
        out.append(f"{s['key']} {n} ({why})")
    return out


def say_plan(p: dict, since: str, out, spread_over: list[str] = ()) -> None:
    print(f"Since {since[:8]}: {len(p['files'])} changed file(s).", file=out)
    if not p["files"]:
        print("  Nothing changed since the last green state.", file=out)
    if p["full"]:
        print("  Needs the full run (crissp/check-all.sh), because:", file=out)
        for r in p["full"][:6]:
            print(f"    - {r}", file=out)
        return
    if p["nothing"]:
        print(f"  Notes only, nothing to test: {len(p['nothing'])} file(s)", file=out)
    if p["light"]:
        print("  Light checks: " + ", ".join(p["light"]), file=out)
    if p["suites"]:
        print("  Suites: " + ", ".join(p["suites"]), file=out)
    if spread_over:
        print("  Workers: " + ", ".join(spread_over), file=out)
    print(f"  About {p['minutes']} min.", file=out)
    for s in p.get("split", []):
        took = (
            f"took {s['minutes']} min last time" if s["measured"] else f"takes about {s['minutes']} min (suites.json)"
        )
        print(
            f"  Advice: {s['label']} {took}, and every change in its part runs all of it. Split that part into smaller "
            "ones (several backends or frontends, CRISSP.md: Several parts), so crissp/check.sh runs only the one "
            "that changed.",
            file=out,
        )


def say_tripwire(root: Path, out, keep: bool = True) -> None:
    """F-180: what an agent did in this project's sessions to get around the rules, said and kept in the results
    (F-195: never in the backlog; a plan keeps nothing)."""
    import tripwire  # the sessions' readers: only when a check runs

    tripwire.run(root, out, save_them=keep)


def graded(root: Path, run, args: list[str], out) -> tuple[int, str]:
    """F-179: the run, on a fresh checkout of the commit (on CI: in place), never on the working tree; (its exit
    code, where it ran)."""

    def step(folder: Path, env: dict) -> int:
        # crissp's own checkout tests its engine: the checkout's own scripts, never the working tree's
        runner = str(folder / "crissp/testsuite/run.sh") if guards.is_engine(folder) else script("run.sh")
        # F-200: the developer's PATH, the checkout's own venvs (lib/clean.py, environment)
        return run([runner, *args], cwd=folder, env={**env, "CRISSP_ROOT": str(folder)}).returncode

    try:
        code, where = clean.run_clean(root, step)
    except RuntimeError as e:
        print(f"Not run: {e}", file=out)
        return 1, ""
    print(f"(tested: a {where} of {git(root, 'rev-parse', '--short', 'HEAD').stdout.strip()})", file=out)
    return code, where


def say_loosened(root: Path, since: str, out) -> list[str]:
    """What the project's rules refuse since the last green state, said (lib/commit_rules.py, the table the commit hook
    runs): a gate loosened without the product owner's approval (F-176; crissp's own checkout is held by its review
    instead), a changed function over crissp's limits that did not get simpler (E11-F2-01), changed code no test
    reaches and a test changed with its code (AI-SDLC-014); the refusals, and the notes to review after them."""
    verdict = commit_rules.since(root, since)
    for line in verdict.refused:
        print(f"  ✗ {line}", file=out)
    for line in verdict.notes:
        print(f"  · {line}", file=out)
    return verdict.refused


def say_red_first(root: Path, since: str, out) -> list[str]:
    """E11-F11-02: each test the changes since the last green state add that is not green at HEAD and red before them
    (lib/test_first.py red_first: it runs tests, so on the run only, never --plan), said."""
    refused = test_first.red_first(root, since)
    for line in refused:
        print(f"  ✗ {line}", file=out)
    return refused


NOT_GREEN = (
    "Not green: fix what failed above (logs in crissp/testsuite/results), commit, and run crissp/check.sh again."
)


def not_ready(root: Path, results: Path, err) -> int | None:
    """Why crissp/check.sh cannot start (exit 2): no full run yet, or changes not committed; None when it can."""
    if not (results / "release.json").is_file():
        print("No full run yet: start with crissp/check-all.sh.", file=err)
        return 2
    loose = uncommitted(root)
    if loose:
        print(
            "Commit your changes first: crissp/check.sh tests what is committed (that is what gets deployed).", file=err
        )
        print("\n".join(loose[:10]), file=err)
        return 2
    return None


def the_plan(root: Path, since: str, err) -> tuple[dict, dict] | None:
    """The project's configuration and what the changes since the last green commit need run; None when it cannot be
    made (said)."""
    try:
        conf = project.load(root)
        return conf, impact.plan(impact.changed_since(since, root), conf, root)
    except (subprocess.CalledProcessError, project.ConfigError) as e:
        print(f"The plan could not be made: {getattr(e, 'stderr', '') or e}".strip(), file=err)
        return None


def release_notes_hold(root: Path, light: list[str], out) -> bool:
    """The light check the plan asks for (the release notes), said; whether it holds."""
    ok = True
    for _check in light:  # the one light check: the release notes
        problems = impact.check_release_notes(root)
        print(f"▸ {'Release notes (VERSION, CHANGELOG.md)':<44}" + ("FAILED" if problems else "passed"), file=out)
        for line in problems:
            print(f"  - {line}", file=out)
        ok = ok and not problems
    return ok


def say_gate(results: Path, out) -> None:
    """A red coverage gate's problems (at most 40), so they are seen without opening its log."""
    gate_log = results / "gate.log"
    if not gate_log.is_file() or "coverage gate: RED" not in gate_log.read_text():
        return
    for line in [x for x in gate_log.read_text().splitlines() if x.startswith("✗")][:40]:
        print(line, file=out)


def run_suites(root: Path, run, suites: list[str], out) -> tuple[bool, str]:
    """The suites the plan names, on a clean checkout of the commit: (green, where they ran)."""
    if not suites:
        return True, "nothing to run"
    out.flush()
    code, where = graded(root, run, ["--quick", *suites], out)
    say_gate(project.results(root), out)
    return code == 0, where


def certify(root: Path, p: dict, where: str, out) -> int:
    """A green run moves the release certificate to this commit, unless release.py says why not."""
    why = release.advance({**p, "passed": True, "where": where}, root, project.results(root))
    for line in why:
        print(f"  - {line}", file=out)
    print("Certificate not moved." if why else f"Certificate moved: green for this commit.\n{GREEN}", file=out)
    return 1 if why else 0


def verify(root: Path, p: dict, *, run, out, loosened: list[str]) -> int:
    """What the plan asks for, run; a green run certified, anything red said."""
    notes = release_notes_hold(root, p["light"], out)
    suites, where = run_suites(root, run, p["suites"], out)
    if loosened or not notes or not suites:
        print(NOT_GREEN, file=out)
        return 1
    return certify(root, p, where, out)


@dataclass(frozen=True)
class Io:
    """What crissp/check.sh runs its commands with (subprocess.run, or a stand-in) and where it says what it found."""

    run: Callable
    out: object
    err: object

    @classmethod
    def of(cls, run: Callable, out=None, err=None) -> "Io":
        return cls(run, out or sys.stdout, err or sys.stderr)


def since_green(root: Path, plan_only: bool, io: Io) -> int:
    """crissp/check.sh with the lock held: the plan since the last green commit, said, and (unless --plan) run."""
    results = project.results(root)
    stop = not_ready(root, results, io.err)
    if stop:
        return stop
    if not plan_only and io.run([script("setup.sh")], cwd=root).returncode != 0:
        return 1
    since = json.loads((results / "release.json").read_text())["commit"]
    made = the_plan(root, since, io.err)
    if made is None:
        return 2
    conf, p = made
    say_plan(p, since, io.out, spread(conf, p["suites"], root, dict(os.environ)))
    loosened = say_loosened(root, since, io.out)
    say_tripwire(root, io.out, keep=not plan_only)
    if p["full"]:
        return 3
    if plan_only:
        return int(bool(loosened))
    return verify(root, p, run=io.run, out=io.out, loosened=loosened + say_red_first(root, since, io.out))


def changed(root: Path, plan_only: bool, *, run=subprocess.run, out=None, err=None) -> int:
    """crissp/check.sh: only what the changes since the last green commit can affect; one run at a time."""
    io = Io.of(run, out, err)
    if not is_checkout(root):
        print(NOT_GIT, file=io.err)
        return 2
    lock = Lock(project.results(root), "check.sh" + (" --plan" if plan_only else ""))
    busy = None if plan_only else lock.take()
    if busy:
        print(busy, file=io.err)
        return 4
    try:
        return since_green(root, plan_only, io)
    finally:
        if not plan_only:
            lock.free()


def without_git(root: Path, run, out, err) -> int:
    """crissp/check-all.sh outside a git checkout: every step, and no certificate."""
    print(
        "Not a git checkout: this run proves the tree as it is, but writes no release certificate (run git init "
        "and commit for one).",
        file=err,
    )
    if run([script("setup.sh")], cwd=root).returncode != 0:
        return 1
    status = run([script("run.sh")], cwd=root).returncode
    print(
        "Every step passed (no certificate: not a git checkout)."
        if status == 0
        else "Not green: fix what failed above (logs in crissp/testsuite/results).",
        file=out,
    )
    return status


def not_committed(root: Path, err) -> bool:
    """Whether the run would prove something else than committed code: no commit yet, or changes not committed; said."""
    if git(root, "rev-parse", "--verify", "-q", "HEAD").returncode != 0:
        print(
            "No commit yet: commit first. The run is only valid for committed code (that is what gets deployed).",
            file=err,
        )
        return True
    loose = uncommitted(root)
    if loose:
        print(
            "Commit your changes first: the run is only valid for committed code (that is what gets deployed).",
            file=err,
        )
        print("\n".join(loose[:10]), file=err)
    return bool(loose)


def say_coverage_baseline(root: Path, out) -> None:
    """After a green full run: the coverage baseline it wrote or raised, to commit."""
    state = git(root, "status", "--porcelain", "--", "crissp/testsuite/coverage-baseline.json").stdout
    if state.startswith("??"):  # F-06: a new project's first full run wrote the baseline; say what is left, plainly
        print(
            "This was the first full run: it wrote the coverage baseline. Commit it, then crissp/check.sh moves "
            "the certificate to that commit:\n  git add crissp/testsuite/coverage-baseline.json && git commit -m "
            '"Coverage baseline" && crissp/check.sh',
            file=out,
        )
    elif state.strip():
        print(
            "The coverage baseline went up: commit crissp/testsuite/coverage-baseline.json (crissp/check.sh then "
            "moves the certificate to that commit).",
            file=out,
        )


def say_release_gate(root: Path, results: Path, out) -> None:
    """The release gate after a full run: green for this commit, or why not."""
    why = release.check(root, results)
    for line in why:
        print(f"  - {line}", file=out)
    if not why:
        print(f"Release gate: green for this commit.\n{GREEN}", file=out)
        say_coverage_baseline(root, out)
        return
    print("Release gate: not green.", file=out)
    print(
        "Not green: fix what failed above (logs in crissp/testsuite/results), commit, and run crissp/check-all.sh "
        "again.",
        file=out,
    )


def certified_run(root: Path, run, out) -> int:
    """The full run of committed code, its result kept as the release certificate and the gate said."""
    if run([script("setup.sh")], cwd=root).returncode != 0:
        return 1
    results = project.results(root)
    say_tripwire(root, out)
    release.start(root, results)
    out.flush()
    status, where = graded(root, run, [], out)
    release.finish(root, results, where)
    print(file=out)
    say_release_gate(root, results, out)
    return status


def everything(root: Path, run=subprocess.run, out=None, err=None) -> int:
    """crissp/check-all.sh: the full run, one at a time; outside git without a certificate, else of committed code."""
    out = out or sys.stdout
    err = err or sys.stderr
    lock = Lock(project.results(root), "check-all.sh")
    busy = lock.take()
    if busy:
        print(busy, file=err)
        return 4
    try:
        if not is_checkout(root):
            return without_git(root, run, out, err)
        if not_committed(root, err):
            return 2
        return certified_run(root, run, out)
    finally:
        lock.free()


def main(argv: list[str], root: Path | None = None) -> int:
    root = root or project.root()
    args = argv[1:]
    if args[:1] == ["all"] and len(args) == 1:
        return everything(root)
    if args[:1] == ["changed"] and args[1:] in ([], ["--plan"]):
        return changed(root, args[1:] == ["--plan"])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":  # pragma: no cover — run by crissp/check.sh and check-all.sh; main() is tested
    project.script(main)
