"""The product owner closes the tripwire hits they have seen (E6-F7-02, F-212): crissp tripwire --seen.

Every crissp check reads every session the project ever had, so without this an old hit came back forever and a fresh
trick drowned in old ones. Closing a hit is the product owner's alone, or an agent clears its own trail: the ids go
into crissp/testsuite/tripwire-seen.json, a gate, recorded with the same yes as crissp approve (their Approve in their
agent's own question, at the terminal, or signed by a platform the project trusts: lib/gatekeep.py). A seen file whose
content is not approved closes nothing (lib/tripwire.py: closed). A hit is one session and trick, so the same trick in
a new session is open again.

    content(ids)                   the seen file's bytes: the ids, sorted, so the same hits ask the same question
    close(root, why, *, yes, ...)  closes the open hits after the yes; without it the file stays as it was and the one
                                   question to ask is said
    main(argv, root)               crissp tripwire --seen [--why "..."]

Standard library only.
"""

import json
import os
import sys
from pathlib import Path

import gatekeep
import sessionview as sv
import tripwire

USAGE = 'usage: crissp tripwire --seen [--why "what was done about them"]'


def content(ids) -> bytes:
    return (json.dumps({"seen": sorted(set(ids))}, indent=1) + "\n").encode()


def _put_back(path: Path, before: bytes | None) -> None:
    if before is None:
        path.unlink(missing_ok=True)
    else:
        path.write_bytes(before)


def close(
    root: Path,
    why: str,
    *,
    yes: gatekeep.Yes = gatekeep.ASK,
    out=sys.stdout,
    projects: Path = sv.PROJECTS,
    vibe_home: Path | None = None,
) -> int:
    """Close every open hit (got through, not closed yet) once the product owner says yes; 0 when closed or nothing
    was open, 1 with the question to ask when there is no yes yet."""
    found = tripwire.sorted_out(root, tripwire.scan(root, projects, vibe_home))["hits"]
    if not found:
        print("Nothing to close: no tripwire hit is open.", file=out)
        return 0
    for h in found:
        print(f"  {h['source']} session {h['session'][:8]}: an agent {h['what']}{tripwire.times(h)}", file=out)
    path = Path(root) / tripwire.SEEN
    before = path.read_bytes() if path.is_file() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content(tripwire.closed(root) | {h["id"] for h in found}))
    n = len(found)
    reason = why.strip() or f"the product owner has seen {n} tripwire hit{'s' if n > 1 else ''} and dealt with them"
    done = gatekeep.approve(root, [tripwire.SEEN], reason, yes, out=out)
    if done != 0:
        _put_back(path, before)
    return done


def main(argv: list[str], root: Path | None = None, **where) -> int:
    """crissp tripwire --seen [--why "..."]; where: the yes and the session folders (tests set them)."""
    root = Path(root or os.environ.get("CRISSP_ROOT") or os.getcwd()).resolve()
    args = list(argv)
    why = ""
    if "--why" in args:
        at = args.index("--why")
        if at + 1 >= len(args):
            print(USAGE)
            return 2
        why = args.pop(at + 1)
        args.pop(at)
    if args != ["--seen"]:
        print(USAGE)
        return 2
    return close(root, why, **where)


if __name__ == "__main__":  # pragma: no cover - run by the crissp command (crissp tripwire); main() is tested
    sys.exit(main(sys.argv[1:]))
