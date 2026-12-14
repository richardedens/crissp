"""crissp approve's routes (E11-F12-06): the approvals that are no gate's change, each in a module of its own. A new
route is one row in ROUTES, never a line in gatekeep.py (lib/gatekeep.py keeps only the gate's own approval).

    ROUTES                    a route's name (the first word after crissp approve) to its module, whose
                              main(argv, root) takes the words after the name and the project's root:
                                crissp approve test <item> [<criterion>]
                                           an item's tests (lib/approve_tests.py, E12-F2-06)
                                crissp approve amendment [<id>]
                                           a PBI's amendment (lib/approve_amendment.py, E11-F11-07)
    dispatch(argv, root)      the route's exit code when argv[0] names a route, else None (a gate's change)

Standard library only.
"""

from pathlib import Path

import approve_amendment
import approve_tests

ROUTES = {"test": approve_tests, "amendment": approve_amendment}


def dispatch(argv: list[str], root: Path) -> int | None:
    """The exit code of the route argv names first, given the rest of argv and the root; None when argv names none."""
    if not argv or argv[0] not in ROUTES:
        return None
    return ROUTES[argv[0]].main(argv[1:], root)
