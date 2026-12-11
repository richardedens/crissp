"""A stand-in for lizard that also measures crissp's planted knots (lib/canary.py) as the real one does: the helper the
hook, check and touch tests share, so no test makes a real lizard run (E11-F3-02)."""

PLANTED = {"name": "knot", "line": 1, "end": 40, "ccn": 20, "nloc": 40, "params": 1}


def planted(measure):
    """measure (files → their functions) for the code; the planted knots at complexity 20, as lizard sees them."""
    return lambda files: {
        p: [PLANTED] if p.startswith("crissp-canary/") else measure({p: t})[p] for p, t in files.items()
    }
