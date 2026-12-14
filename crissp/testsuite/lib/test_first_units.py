"""Test first (E11-F10-13), the code side: the functions and components of a code file, each with its content without
its name, so a change of behaviour is told from a pure move or rename.

    units(rel, text)          {name: its content}: Python's top-level functions and the methods of its classes
                              (Class.method), read with ast (no comments, no layout, no docstring); the top-level
                              functions, components and hooks of TypeScript and JavaScript, read with crissp's tokenizer
                              (lib/arch_lexer.py, no comments, no layout)
    changed(changes, conf)    each function that is new or whose content changed, in the code the quality step measures
                              (lib/touch.py judged: no tests, nothing vendored); one whose content was in the code
                              before, in any file, was moved or renamed: no change of behaviour
    said(tokens)              tokens as one text to compare
    text(data)                the bytes of a change as text ("" for none)

Standard library only.
"""

import ast
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_calls
import arch_frontend
import arch_lexer
import touch

FRONTEND = arch_frontend.SUFFIXES
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


@dataclass(frozen=True)
class Changed:
    """A function of the code whose behaviour may have changed: its file, its name, and whether it is new."""

    rel: str
    name: str
    new: bool


def text(data: bytes | None) -> str:
    return "" if data is None else data.decode(errors="replace")


def said(tokens: list) -> str:
    return " ".join(f"{t.kind}:{t.value}" for t in tokens)


def tokens(rel: str, source: str) -> list:
    return arch_lexer.tokens(source, jsx=not rel.endswith(".ts"))


def _body(node: ast.AST) -> list[ast.stmt]:
    """A function's statements without its docstring."""
    body = node.body
    first = body[0] if body else None
    doc = isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str)
    return body[1:] if doc else body


def _content(node: ast.AST) -> str:
    """A function as ast reads it, without its name, line numbers or docstring."""
    parts = [*node.decorator_list, node.args, *_body(node), *([node.returns] if node.returns else [])]
    return type(node).__name__ + "|" + "|".join(ast.dump(part) for part in parts)


def python_units(source: str) -> dict[str, str]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}
    found = {}
    for node in tree.body:
        inside = node.body if isinstance(node, ast.ClassDef) else [node]
        prefix = f"{node.name}." if isinstance(node, ast.ClassDef) else ""
        found.update({prefix + f.name: _content(f) for f in inside if isinstance(f, FUNCTIONS)})
    return found


def frontend_units(rel: str, source: str) -> dict[str, str]:
    toks = tokens(rel, source)
    decls = arch_calls.declarations(toks)
    return {d.name: said(toks[d.start + 2 : d.end]) for d in decls if d.top and d.params is not None}


def units(rel: str, source: str) -> dict[str, str]:
    if rel.endswith(".py"):
        return python_units(source)
    return frontend_units(rel, source) if rel.endswith(FRONTEND) else {}


def _code(changes, conf: dict) -> list[tuple[str, bytes | None, bytes | None]]:
    return [(rel, old, new) for rel, old, new in changes if old != new and touch.judged(rel, conf)]


def changed(changes, conf: dict) -> list[Changed]:
    """Each new or changed function of the changed code; a moved or renamed one (its content was there) is none."""
    code = _code(changes, conf)
    before = {rel: units(rel, text(old)) for rel, old, _ in code}
    was = {content for found in before.values() for content in found.values()}
    out = []
    for rel, _, new in code:
        now = units(rel, text(new)) if new is not None else {}
        out += [Changed(rel, name, name not in before[rel]) for name, content in now.items() if content not in was]
    return out
