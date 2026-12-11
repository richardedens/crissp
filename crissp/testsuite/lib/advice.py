"""What Claude's measured work advises (lib/measure.py measures it): each recommendation with the measured fact behind
it, nothing recommended without one; and how a number is said. Standard library only."""

from collections import Counter

LONG = 300_000  # a history this long is a long history


def words(n: float) -> str:
    """A number as a person says it: 12.6 million, 58 thousand, 940."""
    if n >= 1e6:
        return f"{n / 1e6:.1f} million"
    if n >= 1e3:
        return f"{round(n / 1e3)} thousand"
    return f"{round(n)}"


def first_time_right(states: list[str]) -> bool | None:
    """True: review → done without going back first. False: sent back from review. None: not accepted yet."""
    if "done" not in states or "review" not in states[: states.index("done")]:
        return None
    first = states.index("review")
    return next(s for s in states[first + 1 :] if s != "review") == "done"


Recommendation = tuple[str, str]  # what to change, the measured fact behind it


def long_histories(timed: list[dict]) -> list[Recommendation]:
    """Requests that carried a long history into Claude: start fresh per feature."""
    long = [q for q in timed if q["start"] > LONG]
    if not long:
        return []
    cost = sum(q["tokens"] for q in long)
    return [
        (
            "Start a new session for each feature or question.",
            f"{len(long)} of {len(timed)} requests carried a history longer than {words(LONG)} tokens into "
            f"Claude; together they used {words(cost)} tokens. Most of that history was about earlier work.",
        )
    ]


def many_trips(timed: list[dict]) -> list[Recommendation]:
    """Requests of more than 25 round trips: agree the plan first."""
    many = [q for q in timed if len(q["trips"]) > 25]
    if not many:
        return []
    return [
        (
            "Agree the plan first, then let Claude batch its steps.",
            f"{len(many)} requests took more than 25 round trips (the most: {max(len(q['trips']) for q in many)}). "
            "Every round trip sends the whole history again.",
        )
    ]


def grown_by_tool(timed: list[dict]) -> Counter:
    """What each tool added to the history over all requests (a round trip's growth shared by its tools)."""
    grew: Counter = Counter()
    for q in timed:
        for tools, amount in q["grew_by"].items():
            names = tools.split(" + ")
            for tool in names:
                grew[tool] += amount // len(names)
    return grew


def advice_for(tool: str) -> str:
    """What to do about the tool that adds the most to the history."""
    if "chrome" in tool:
        return "Take browser screenshots small, and only when they decide something."
    if tool in ("Bash", "Read", "Grep"):
        return "Let a subagent search and read, and bring back only its conclusion; cut long command output."
    return f"Look at what {tool} returns: it adds the most to the history."


def biggest_grower(timed: list[dict]) -> list[Recommendation]:
    """The tool that added the most to the history, with what to do about it."""
    grew = grown_by_tool(timed)
    if not grew:
        return []
    tool, amount = grew.most_common(1)[0]
    return [(advice_for(tool), f"{tool} added the most to the history: {words(amount)} tokens over all requests.")]


def unmeasured_first_time(items: dict[str, list[str]]) -> list[Recommendation]:
    """No item went from review to done in git yet: first time right cannot be measured."""
    if any(first_time_right(s) is not None for s in items.values()):
        return []
    return [
        (
            "Commit each item on its own and move it to review, so first time right can be measured.",
            "No backlog item has gone from review to done in git yet.",
        )
    ]


def one_way(timed: list[dict], listed: list[dict]) -> list[Recommendation]:
    """Only one way of working recorded: nothing to compare with."""
    if len(listed) != 1 or not timed:
        return []
    return [
        (
            "Write the next way of working down with its start date in crissp/testsuite/ways-of-working.json.",
            "Only one way of working is recorded: without a second there is nothing to compare.",
        )
    ]


def recommendations(qs: list[dict], items: dict[str, list[str]], listed: list[dict]) -> list[Recommendation]:
    """What to change, each with the measured fact behind it (nothing is recommended without one)."""
    timed = [q for q in qs if q["trips"]]
    return [
        *long_histories(timed),
        *many_trips(timed),
        *biggest_grower(timed),
        *unmeasured_first_time(items),
        *one_way(timed, listed),
    ]
