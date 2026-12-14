"""Test first since a commit (E11-F11-02 AC-16): crissp check judges rule 2 of lib/test_first.py (a change has a test)
over the changes since the last green commit as one, and rule 3 (tests apart from the code) per commit, so a test
changed in a commit of its own is apart even when a later commit of the range changes the code it reaches; a test
changed in the same commit as that code is named, wherever the commit sits in the range. The commit hook judges one
commit already (lib/test_first.py structural).

    commits(root, base)               the commits from base to HEAD, oldest first, merges left out (a merge is not
                                      judged: the commits it brings in are)
    changes_of(root, commit)          each file the commit changed against its parent: (file, then, now)
    structural(root, changes, base)   rule 2 over the changes from base to HEAD, rule 3 over each commit of them

git runs without git's own environment (lib/test_first_tree.py git), so a run under the commit hook never touches the
hook's index. Standard library only.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_first
from test_first_tree import git
from test_first_units import text

AGAINST_PARENT = ("-r", "--root", "--no-commit-id", "--name-only", "-z", "--no-renames")


def commits(root: Path, base: str) -> list[str]:
    """The branch's own commits from base to HEAD, oldest first, merges left out (none when git cannot tell)."""
    done = git(root, "rev-list", "--reverse", "--no-merges", f"{base}..HEAD")
    return text(done.stdout).split()


def _blob(root: Path, spec: str) -> bytes | None:
    done = git(root, "cat-file", "blob", spec)
    return done.stdout if done.returncode == 0 else None


def changes_of(root: Path, commit: str) -> list[tuple[str, bytes | None, bytes | None]]:
    """Each file the commit changed against its parent (the first commit against nothing): (file, then, now)."""
    listed = git(root, "diff-tree", *AGAINST_PARENT, commit)
    names = [n for n in text(listed.stdout).split("\0") if n]
    return [(n, _blob(root, f"{commit}^1:{n}"), _blob(root, f"{commit}:{n}")) for n in names]


def apart_in(root: Path, commit: str) -> list[str]:
    """Rule 3 over one commit: each existing test whose expectations changed together with the code it reaches."""
    changes = changes_of(root, commit)
    made = test_first.seen_of(root, changes, f"{commit}^1")
    return test_first.apart(made[0], changes) if made else []


def structural(root: Path, changes, base: str, reach: test_first.Reach = test_first.REACH) -> list[str]:
    """Rules 2 and 3 since base: rule 2 over the changes from base to HEAD, rule 3 over each commit of the range."""
    root = Path(root)
    return test_first.pinned(root, changes, base, reach) + [
        line for commit in commits(root, base) for line in apart_in(root, commit)
    ]
