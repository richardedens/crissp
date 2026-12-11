"""Splitting that only games the counter (E11-F2-04): what lib/touch.py refuses in a new function besides its scores.

A function split into part1 and part2, or a function that only hands its arguments on to the next, passes the
complexity counter and fails the reader. The hook cannot judge meaning; these two cheap signs it can:

- meaningless(name, siblings): a bare generic name (helper, handle, process, doStuff ...), a generic name with a number
  (part1, step_2, helper3), or a numbered copy of a function next to it (price2 beside price). A number that belongs to
  the name stays allowed (utf8, sha256, base64, int32).
- pass_through(source, line, new): a Python function whose only statement calls another new function with exactly its
  own arguments, in order (a docstring aside). Calling a function that was there before is a seam, not a game.

Standard library only.
"""

import ast
import re

BARE = {"helper", "helpers", "handle", "handler", "process", "dostuff", "do_stuff", "doit", "do_it", "stuff", "misc"}
GENERIC = {
    "part",
    "step",
    "helper",
    "func",
    "fn",
    "function",
    "method",
    "handler",
    "handle",
    "process",
    "do",
    "stage",
    "phase",
    "section",
    "chunk",
    "piece",
    "block",
    "util",
    "tmp",
    "temp",
    "new",
    "inner",
    "sub",
    "impl",
    "aux",
}
NUMBERED = re.compile(r"(?P<stem>[A-Za-z_]+?)_?\d+")


def meaningless(name: str, siblings: set[str]) -> bool:
    """A name that says nothing about what the function does or gives back."""
    prefix, _, base = name.rpartition(".")
    if base.lower() in BARE:
        return True
    numbered = NUMBERED.fullmatch(base)
    if numbered is None:
        return False
    stem = numbered["stem"].rstrip("_")
    return stem.lower() in GENERIC or f"{prefix}.{stem}".lstrip(".") in siblings


def _function_at(source: str, line: int) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    kinds = (ast.FunctionDef, ast.AsyncFunctionDef)
    return next((n for n in ast.walk(tree) if isinstance(n, kinds) and n.lineno == line), None)


def _statements(node) -> list[ast.stmt]:
    """The body without its docstring."""
    first = node.body[0]
    docstring = (
        isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)
    )
    return node.body[1:] if docstring else node.body


def _call(statement: ast.stmt) -> ast.Call | None:
    value = statement.value if isinstance(statement, (ast.Return, ast.Expr)) else None
    return value if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) else None


def pass_through(source: str, line: int, new: set[str]) -> str | None:
    """The new function this one only hands its own arguments on to, or None."""
    node = _function_at(source, line)
    body = _statements(node) if node is not None else []
    call = _call(body[0]) if len(body) == 1 else None
    if call is None or call.keywords or call.func.id not in new:
        return None
    own = [a.arg for a in node.args.args]
    handed = [a.id if isinstance(a, ast.Name) else None for a in call.args]
    return call.func.id if handed == own else None
