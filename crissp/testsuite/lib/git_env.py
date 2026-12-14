"""Git's own environment, kept out of what crissp starts (F-217, F-228): under a commit hook git sets GIT_DIR and
GIT_INDEX_FILE, and a git run (a worktree add, a test's own git init) that inherits them writes the repository being
committed, its index first.

    without_git(env)   the environment without git's own variables (GIT_DIR, GIT_INDEX_FILE, GIT_WORK_TREE …)

Standard library only.
"""


def without_git(env) -> dict:
    """The environment without git's own variables (GIT_DIR, GIT_INDEX_FILE, GIT_WORK_TREE …)."""
    return {name: value for name, value in env.items() if not name.startswith("GIT_")}
