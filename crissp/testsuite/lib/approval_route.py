"""Where the product owner's yes comes from (F-176, F-187, F-203, E12-F2-06): the one route crissp approve takes, for a
gate and a test alike. There are three ways in and no other:

    1. a platform the project trusts: its signed answer, checked against the key approvers.json trusts, as committed
       and approved (lib/approvers.py, lib/signed.py)
    2. the product owner's Approve in their agent's own question tool, read from the session log the agents' guard
       protects (lib/asked.py)
    3. approve typed at a terminal with a person at it (/dev/tty, never an agent's piped stdin)

    said(asking, yes, out)   the Said of the first route that holds, else None with why (a refused signature) or
                             the one question to ask
    tty_yes(question)        route 3: the answer read from the terminal itself
    who(root)                the person at this machine: git's user.name, else $USER
    options(argv, names)     crissp approve's command line: ({flag: value}, the other words)

Standard library only.
"""

import datetime
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

import approvers
import asked
from approvals_file import Said, approved


def tty_yes(question: str, opener=open, err=sys.stderr, path="/dev/tty") -> bool:
    """The product owner's yes, read from the terminal itself: an agent's tool has none, so it cannot answer.
    A terminal cannot seek, so it is opened twice (write, read): "r+" in text mode raises UnsupportedOperation."""
    try:
        with opener(path, "w", encoding="utf-8") as out, opener(path, encoding="utf-8") as tty:
            out.write(question)
            out.flush()
            return tty.readline().strip() == "approve"
    except OSError as e:
        print(f"(no terminal: {type(e).__name__}: {e})", file=err)
        return False


def who(root: Path) -> str:
    done = subprocess.run(["git", "-C", str(root), "config", "user.name"], capture_output=True, text=True, check=False)
    return done.stdout.strip() or os.environ.get("USER", "") or "the product owner"


@dataclass(frozen=True)
class Yes:
    """Where the product owner's yes comes from: their agent's own question, else the terminal (ask), or a platform
    the project trusts (platform: by, via and its signed answer); now: the clock (tests set it)."""

    ask: Callable[[str], bool] = tty_yes
    platform: dict | None = None
    now: Callable | None = None


ASK = Yes()  # the product owner's yes in their agent's own question, else at the terminal


@dataclass(frozen=True)
class Asking:
    """One question to the product owner: what it approves (the contents and why, which a platform signs), the
    question itself, the command that asks it again, and how to hear their answer in their agent's own app."""

    root: Path
    contents: list[tuple[str, bytes | None]]
    why: str
    question: str
    again: str
    listen: Callable[[], str | None]


def stamp(now: Callable) -> str:
    """The time, ISO, keeping a given zone (F-185), else this machine's."""
    when = now()
    return (when if when.tzinfo else when.astimezone()).isoformat(timespec="seconds")


def _platform(asking: Asking, yes: Yes) -> Said:
    """Route 1: the platform's signed answer, checked against approvers.json as committed and approved; else
    approvers.RefusedError, with why."""
    trust = approvers.committed(asking.root)
    if trust is not None and not approved(asking.root, approvers.APPROVERS, trust):
        raise approvers.RefusedError(
            f"{approvers.APPROVERS} as committed is not approved by the product owner: no approver is trusted yet."
        )
    platform = yes.platform or {}
    current = (yes.now or (lambda: datetime.datetime.now(datetime.UTC)))()
    at = approvers.verify(trust, asking.contents, asking.why, signer=platform, now=current.astimezone())
    return Said(platform["via"], platform["by"], at.isoformat(timespec="seconds"), platform["answer"])


def said(asking: Asking, yes: Yes, out: TextIO) -> Said | None:
    """The product owner's yes on one of the three routes, or None: why a signature is refused, or the question."""
    if yes.platform is not None:
        try:
            return _platform(asking, yes)
        except approvers.RefusedError as e:
            print(f"Not approved: {e}", file=out)
            return None
    route = asking.listen()
    if route is None and yes.ask(f"{asking.question}\nType approve: "):
        route = "terminal"
    if route is None:
        print(asked.how_to_ask(asking.question, asking.again), file=out)
        return None
    return Said(route, who(asking.root), stamp(yes.now or datetime.datetime.now))


def options(argv: list[str], names: tuple[str, ...]) -> tuple[dict[str, str], list[str]]:
    """The flags among names that have a value ({"why": ...}), and the other words, in order."""
    given, words, i = {}, [], 0
    while i < len(argv):
        if argv[i] in names and i + 1 < len(argv):
            given[argv[i][2:]], i = argv[i + 1], i + 2
            continue
        words.append(argv[i])
        i += 1
    return given, words
