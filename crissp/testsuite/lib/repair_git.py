"""What crissp repair (lib/repair.py) puts in place in git: the lint before every commit (F-50, F-205), and whether
git says yes in the project (a commit, a tracked file). Standard library only.
"""

import shutil
import subprocess
from pathlib import Path

import hook  # F-50: the lint before every commit, shared with crissp init
from repair_kit import TEMPLATE, Repair, brought_in, is_engine


def git_ok(root: Path, *args: str) -> bool:
    """Whether git says yes (exit 0) in the project; False without git at all."""
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, check=False).returncode == 0
    except OSError:  # no git at all
        return False


def committed(root: Path) -> bool:
    return git_ok(root, "rev-parse", "--verify", "-q", "HEAD")


def fix_hook(root: Path) -> Repair | None:
    """F-50: .githooks/pre-commit (the template's) and core.hooksPath on it, so git lints before every commit. The
    framework's own checkout commits its hook: there it is only turned on. Hooks of the project's own: needs(). F-205:
    the hook is crissp's (the commit check refuses another), so an older crissp's hook is crissp's own again."""
    if not (brought_in(root) or is_engine(root)):
        return None
    path = root / hook.HOOKS / "pre-commit"
    ours = TEMPLATE / "githooks" / "pre-commit"
    missing = not path.exists()
    make = not is_engine(root) and (missing or path.read_bytes() != ours.read_bytes())
    on = hook.state(root) == "off"
    if not make and not on:
        return None
    parts = [
        f"{hook.HOOKS}/pre-commit "
        + ("is not there" if missing else "differs from crissp's (an older crissp's; the commit check refuses it)")
        + " → from the template (the lint steps before every commit)"
    ] * make
    parts += [f"core.hooksPath is not set → {hook.HOOKS} (git runs the lint before every commit)"] * on

    def do() -> None:
        if make:
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ours, path)
            path.chmod(0o755)
        if on:
            hook.turn_on(root)

    return Repair("git-hook", "; ".join(parts), do)
