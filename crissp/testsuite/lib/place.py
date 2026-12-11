"""Which port this project's dashboard uses (crissp/test.sh asks it): F-09.

    python3 crissp/testsuite/lib/place.py <port>   prints "<port> <state> <note>"

- this project's dashboard already answers there (its stamp names this project): `same`, reuse it; F-170: unless
  another crissp started it (its stamp names another crissp than CRISSP_VERSION, or none): `older`, crissp/test.sh
  stops it and starts this crissp's on the same port;
- the port is free: `free`, start there;
- another project's dashboard (or one that does not say whose it is) holds it: leave it alone, try the next port, and
  say so in the note; the first free port, or this project's own dashboard further on, is the answer;
- a program that is no dashboard holds the asked port: `taken` (crissp/test.sh says so: stop it, or set
  CRISSP_DASHBOARD_PORT). The project is CRISSP_ROOT, or the current directory.
"""

import json
import os
import socket
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import project

TRIES = 20  # ports tried after the asked one


def whose(port: int) -> str | None:
    """What answers on the port: None when nothing listens, "" for a program that is no dashboard, the project a
    dashboard serves (or "?" when its stamp does not say)."""
    return answer(port)[0]


def answer(port: int) -> tuple[str | None, str]:
    """(whose, which crissp serves it): whose as whose() says it, and the crissp the stamp names ("" when none)."""
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", port)) != 0:
            return None, ""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/dashboard/stamp", timeout=2) as said:
            stamp = json.loads(said.read(65536))
    except (OSError, ValueError):
        return "", ""
    if not isinstance(stamp, dict) or "stamp" not in stamp:
        return "", ""
    return str(stamp.get("root") or "?"), str(stamp.get("crissp") or "")


def _own(p: int, by: str, running: str | None, note: str) -> tuple[int, str, str]:
    """This project's dashboard on port p: `same`, reuse it (with the note of the ports passed on the way); F-170:
    `older` when another crissp than the running one started it."""
    if running and by != running:
        return (
            p,
            "older",
            f"This project's dashboard on port {p} runs crissp {by or 'from before 0.2.3'}, not {running}",
        )
    return p, "same", note


def _held_by(p: int, found: str) -> str:
    """The note for a port another project's dashboard holds (only the asked port can set it: a program that is no
    dashboard there is `taken`, and past it the note is set already)."""
    return f"Port {p} serves the dashboard of {found if found != '?' else 'a project that does not say which'}"


def place(root: Path, port: int, running: str | None = None) -> tuple[int, str, str]:
    """(port, state, note) for this project's dashboard, starting at the asked port. F-170: running is the crissp that
    asks (CRISSP_VERSION); this project's dashboard started by another crissp is `older`, to be restarted."""
    mine, note = str(Path(root).resolve()), ""
    for p in range(port, port + 1 + TRIES):
        found, by = answer(p)
        if found is None:
            return p, "free", note
        if found == mine:
            return _own(p, by, running, note)
        if found == "" and p == port:
            return p, "taken", ""
        note = note or _held_by(p, found)
    return port, "taken", note


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: place.py <port>", file=sys.stderr)
        return 2
    port, state, note = place(project.root(), int(argv[0]), os.environ.get("CRISSP_VERSION"))
    print(f"{port} {state} {note}")
    return 0


if __name__ == "__main__":  # pragma: no cover — run by crissp/test.sh; main() is tested
    sys.exit(main(sys.argv[1:]))
