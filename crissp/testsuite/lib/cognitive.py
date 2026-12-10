"""Cognitive complexity of Python functions (E11-F1-05, D-05): how hard a function is to read, the way Sonar defines it.

    python3 crissp/testsuite/lib/cognitive.py <file>...    every function's score and each file's code lines, as JSON

The rules (G. Ann Campbell, "Cognitive Complexity", SonarSource), for Python:
- a break in the linear flow counts 1: if, a ternary, for, while, except, match, and each run of like boolean operators
  (a and b and c is one run, a and b or c two); elif and else count 1 too, never more;
- one that is nested counts 1 more for each level it is in: inside an if, else, loop, except, match case, ternary or
  lambda;
- a call of the function to itself (recursion) counts 1;
- with, try, finally, a loop's else, break, continue and a match's cases are no break in the flow.
A nested function is scored on its own (named outer.inner), as lizard does, so the outer one carries none of it.
Standard library only.
"""

import ast
import json
import sys
from collections.abc import Callable
from pathlib import Path

FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


class Score:
    """The cognitive complexity of one function, added up while its body is walked."""

    def __init__(self, name: str) -> None:
        self.name, self.total = name, 0

    def walk(self, nodes, nesting: int) -> None:
        for node in nodes:
            self.node(node, nesting)

    def node(self, node: ast.AST, nesting: int) -> None:
        HANDLERS.get(type(node), _children)(self, node, nesting)

    def flow(self, nesting: int) -> None:
        """A break in the linear flow, nested this deep."""
        self.total += 1 + nesting


def _children(score: Score, node: ast.AST, nesting: int) -> None:
    score.walk(ast.iter_child_nodes(node), nesting)


def _elif(node: ast.If) -> ast.If | None:
    """The elif that follows an if (it sits at the if's own column; an if inside an else sits deeper)."""
    only = node.orelse[0] if len(node.orelse) == 1 else None
    return only if isinstance(only, ast.If) and only.col_offset == node.col_offset else None


def _else(score: Score, node: ast.If, nesting: int) -> None:
    following = _elif(node)
    if following is not None:
        score.total += 1
        score.node(following.test, nesting)
        score.walk(following.body, nesting + 1)
        _else(score, following, nesting)
    elif node.orelse:
        score.total += 1
        score.walk(node.orelse, nesting + 1)


def _if(score: Score, node: ast.If, nesting: int) -> None:
    score.flow(nesting)
    score.node(node.test, nesting)
    score.walk(node.body, nesting + 1)
    _else(score, node, nesting)


def _loop(score: Score, node, nesting: int) -> None:
    score.flow(nesting)
    score.walk([getattr(node, field) for field in ("target", "iter", "test") if hasattr(node, field)], nesting)
    score.walk(node.body, nesting + 1)
    score.walk(node.orelse, nesting + 1)


def _try(score: Score, node, nesting: int) -> None:
    score.walk(node.body, nesting)
    for handler in node.handlers:
        score.flow(nesting)
        score.walk(handler.body, nesting + 1)
    score.walk(node.orelse, nesting)
    score.walk(node.finalbody, nesting)


def _match(score: Score, node: ast.Match, nesting: int) -> None:
    score.flow(nesting)
    score.node(node.subject, nesting)
    for case in node.cases:
        score.walk(case.body, nesting + 1)


def _ternary(score: Score, node: ast.IfExp, nesting: int) -> None:
    score.flow(nesting)
    _children(score, node, nesting + 1)


def _boolean(score: Score, node: ast.BoolOp, nesting: int) -> None:
    score.total += 1  # one run of like operators: ast folds a and b and c into one BoolOp
    _children(score, node, nesting)


def _lambda(score: Score, node: ast.Lambda, nesting: int) -> None:
    score.node(node.body, nesting + 1)


def _call(score: Score, node: ast.Call, nesting: int) -> None:
    if isinstance(node.func, ast.Name) and node.func.id == score.name:
        score.total += 1  # recursion
    _children(score, node, nesting)


def _nested_function(score: Score, node, nesting: int) -> None:
    """Scored on its own: nothing here."""


HANDLERS: dict[type, Callable[[Score, ast.AST, int], None]] = {
    ast.If: _if,
    ast.For: _loop,
    ast.AsyncFor: _loop,
    ast.While: _loop,
    ast.Try: _try,
    ast.TryStar: _try,
    ast.Match: _match,
    ast.IfExp: _ternary,
    ast.BoolOp: _boolean,
    ast.Lambda: _lambda,
    ast.Call: _call,
    ast.FunctionDef: _nested_function,
    ast.AsyncFunctionDef: _nested_function,
    ast.ClassDef: _nested_function,
}


def score(function: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    counted = Score(function.name)
    counted.walk(function.body, 0)
    return counted.total


def _found(node: ast.AST, prefix: str):
    """Every function under node, with its dotted name (Class.method, outer.inner), in the order of the source."""
    for child in ast.iter_child_nodes(node):
        named = f"{prefix}{child.name}" if isinstance(child, (*FUNCTIONS, ast.ClassDef)) else None
        if isinstance(child, FUNCTIONS):
            yield named, child
        yield from _found(child, f"{named}." if named else prefix)


def functions(source: str) -> list[dict]:
    """Every function's cognitive complexity, with where it starts and ends; raises SyntaxError on code that is not
    Python."""
    return [
        {"function": name, "line": node.lineno, "end": node.end_lineno, "cognitive": score(node)}
        for name, node in _found(ast.parse(source), "")
    ]


def code_lines(source: str) -> int:
    """The lines that hold code: blank lines and comment lines left out."""
    return sum(1 for line in source.splitlines() if line.strip() and not line.strip().startswith("#"))


def measure(path: Path) -> dict:
    source = path.read_text(errors="replace")
    try:
        found = functions(source)
    except SyntaxError as e:
        return {"file": str(path), "error": f"not Python: {e.msg} (line {e.lineno})"}
    return {"file": str(path), "code_lines": code_lines(source), "functions": found}


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    print(json.dumps([measure(Path(name)) for name in argv[1:]], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
