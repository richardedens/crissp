"""Test first (E11-F10-13), the test side: which files are tests, the test cases in them and what each expects.

    side(rel)               a file of the tests (test files, their folders, conftest.py): what the base's worktree gets
    python_test(rel)        a pytest file: test_*.py, *_test.py
    frontend_test(rel)      a vitest or jest file: *.test.*, *.spec.*, under __tests__/
    cases(rel, text)        {name: Case}; pytest: test_x, TestX::test_x; vitest and jest: the describe names and the
                            test's (or it's) name, joined with a space, as -t matches them
    added(changes)          each test case the changes add: a new one, or one with new parametrized values (pytest's
                            parametrize, vitest's and jest's .each)
    altered(old, new)       an existing case's expectations changed: its assertions (assert, assert*(), raises, approx,
                            expect(...) chains, assert(...)), or one of its parametrized values is gone or changed

Standard library only.
"""

import ast
import fnmatch
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_calls
from test_first_units import FRONTEND, FUNCTIONS, said, text, tokens

SIDE = ("*/tests/*", "*/test/*", "*/__tests__/*", "*/test_*.py", "*_test.py", "*.test.*", "*.spec.*", "*/conftest.py")
EXPECTING = re.compile(r"assert\w*|raises|warns|approx")  # what a Python test checks with
HEADS = {"describe": "describe", "suite": "describe", "test": "test", "it": "test"}
CALLED = {"each", "skipIf", "runIf"}  # a modifier with its own arguments: .each(table)("name", fn)
MODIFIERS = {"only", "skip", "concurrent", "sequential", "fails", *CALLED}
CHAINS = {"expect", "assert"}


@dataclass(frozen=True)
class Case:
    """A test case: its name, its expectations (normalised, in order) and its parametrized values."""

    name: str
    expects: tuple[str, ...]
    params: tuple[str, ...] = ()


@dataclass(frozen=True)
class Added:
    """A test case the changes add: its file, its name, and whether it is an existing one with new values."""

    rel: str
    name: str
    extended: bool = False


def side(rel: str) -> bool:
    return any(fnmatch.fnmatch("/" + rel, pattern) for pattern in SIDE)


def python_test(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py"))


def frontend_test(rel: str) -> bool:
    parts = rel.split("/")
    named = ".test." in parts[-1] or ".spec." in parts[-1]
    return rel.endswith(FRONTEND) and (named or "__tests__" in parts[:-1])


# --- pytest ---


def _called(func: ast.AST) -> str:
    if isinstance(func, ast.Attribute):
        return func.attr
    return func.id if isinstance(func, ast.Name) else ""


def _expecting(node: ast.AST) -> bool:
    if isinstance(node, ast.Assert):
        return True
    return isinstance(node, ast.Call) and bool(EXPECTING.fullmatch(_called(node.func)))


def _values(decorator: ast.AST) -> list[ast.AST]:
    """The values of a @pytest.mark.parametrize(names, values), or none for any other decorator."""
    if not isinstance(decorator, ast.Call) or _called(decorator.func) != "parametrize" or len(decorator.args) < 2:
        return []
    values = decorator.args[1]
    return values.elts if isinstance(values, ast.List | ast.Tuple) else [values]


def _python_case(name: str, function: ast.AST) -> Case:
    expects = tuple(ast.dump(node) for node in _body_nodes(function) if _expecting(node))
    params = tuple(f"{k}:{ast.dump(v)}" for k, d in enumerate(function.decorator_list) for v in _values(d))
    return Case(name, expects, params)


def _body_nodes(function: ast.AST):
    for statement in function.body:
        yield from ast.walk(statement)


def python_cases(source: str) -> dict[str, Case]:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {}
    found = {}
    for node in tree.body:
        test_class = isinstance(node, ast.ClassDef) and node.name.startswith("Test")
        inside = node.body if test_class else [node]
        prefix = f"{node.name}::" if test_class else ""
        tests = [f for f in inside if isinstance(f, FUNCTIONS) and f.name.startswith("test")]
        found.update({prefix + f.name: _python_case(prefix + f.name, f) for f in tests})
    return found


# --- vitest and jest ---


def _rows(toks: list) -> tuple[str, ...]:
    """The values of a .each(...): the rows of its one array, or its arguments."""
    args = arch_calls.split(toks)
    if len(args) == 1 and args[0][0].value == "[":
        return tuple(said(row) for row in arch_calls.split(args[0][1:-1]))
    return tuple(said(arg) for arg in args)


def _modifiers(toks: list, k: int) -> tuple[int, tuple[str, ...]]:
    """After test or describe: .only, .skip, .each(table), .each`table`; where the call starts, and the values."""
    params: tuple[str, ...] = ()
    while k + 2 < len(toks) and toks[k].value == "." and toks[k + 1].value in MODIFIERS:
        k += 2
        if toks[k - 1].value in CALLED and toks[k].value == "(":
            close = arch_calls.matching(toks, k)
            params += _rows(toks[k + 1 : close])
            k = close + 1
        elif toks[k].kind == "template":
            params += (toks[k].value,)
            k += 1
    return k, params


def _head(toks: list, j: int) -> tuple | None:
    """(kind, title, values, where its arguments open) of a describe, test or it at j, or None."""
    t = toks[j]
    if t.kind != "name" or t.value not in HEADS or (j and toks[j - 1].value == "."):
        return None
    k, params = _modifiers(toks, j + 1)
    starts = k + 1 < len(toks) and toks[k].value == "(" and toks[k + 1].kind in ("string", "template")
    return (HEADS[t.value], toks[k + 1].value, params, k) if starts else None


def _link(toks: list, k: int) -> int | None:
    """Where the link of a chain at k ends: a call's (...) or a .name; None when the chain ends at k."""
    if toks[k].value == "(":
        return arch_calls.matching(toks, k) + 1
    dotted = toks[k].value == "." and k + 1 < len(toks) and toks[k + 1].kind == "name"
    return k + 2 if dotted else None


def _chain(toks: list, j: int) -> int | None:
    """Where an expect(...).to...(...) or assert...(...) chain that starts at j ends, or None."""
    t = toks[j]
    if t.kind != "name" or t.value not in CHAINS or (j and toks[j - 1].value == "."):
        return None
    k = j + 1
    while k < len(toks) and (step := _link(toks, k)) is not None:
        k = step
    return k if k > j + 1 else None


def _expects(toks: list, lo: int, hi: int) -> tuple[str, ...]:
    found, j = [], lo
    while j < hi:
        end = _chain(toks, j)
        if end is None:
            j += 1
            continue
        found.append(said(toks[j:end]))
        j = end
    return tuple(found)


def _blocks(toks: list, lo: int, hi: int, prefix: str) -> list[Case]:
    found, j = [], lo
    while j < hi:
        head = _head(toks, j)
        if head is None:
            j += 1
            continue
        kind, title, params, opens = head
        close = arch_calls.matching(toks, opens)
        name = f"{prefix} {title}".strip()
        found += _blocks(toks, opens + 1, close, name) if kind == "describe" else []
        found += [Case(name, _expects(toks, opens, close), params)] if kind == "test" else []
        j = close + 1
    return found


def frontend_cases(rel: str, source: str) -> dict[str, Case]:
    toks = tokens(rel, source)
    return {case.name: case for case in _blocks(toks, 0, len(toks), "")}


def cases(rel: str, source: str) -> dict[str, Case]:
    if python_test(rel):
        return python_cases(source)
    return frontend_cases(rel, source) if frontend_test(rel) else {}


def altered(old: Case, new: Case) -> bool:
    return old.expects != new.expects or not set(old.params) <= set(new.params)


def _added(rel: str, old: dict[str, Case], new: dict[str, Case]) -> list[Added]:
    fresh = [Added(rel, name) for name in new if name not in old]
    more = [
        Added(rel, name, True) for name, case in new.items() if name in old and set(case.params) - set(old[name].params)
    ]
    return fresh + more


def added(changes) -> list[Added]:
    """Each test case the changes add, file by file."""
    out = []
    for rel, old, new in changes:
        if new is not None and old != new:
            out += _added(rel, cases(rel, text(old)), cases(rel, text(new)))
    return out
