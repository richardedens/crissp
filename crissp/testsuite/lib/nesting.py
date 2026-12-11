"""How deep the blocks of a Python function nest (E11-F5-01), counted the way pylint's too-many-nested-blocks counts
them: if, for, while, try, with and match each open a level; an elif stays on the level of its if; a nested function,
class or lambda is measured on its own, so it adds nothing to the one around it. Standard library only.

    functions(source)   {the line a function starts on: its deepest nesting}
"""

import ast

BLOCKS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.TryStar, ast.With, ast.AsyncWith, ast.Match)
APART = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)


def _is_elif(parent: ast.AST, child: ast.AST) -> bool:
    """An if that is the whole else of an if on the same column: written as elif."""
    return (
        isinstance(parent, ast.If)
        and isinstance(child, ast.If)
        and parent.orelse == [child]
        and child.col_offset == parent.col_offset
    )


def _opens(parent: ast.AST, child: ast.AST) -> bool:
    return isinstance(child, BLOCKS) and not _is_elif(parent, child)


def depth(node: ast.AST, level: int = 0) -> int:
    """The deepest level of blocks under node."""
    inner = [child for child in ast.iter_child_nodes(node) if not isinstance(child, APART)]
    return max((depth(child, level + _opens(node, child)) for child in inner), default=level)


def functions(source: str) -> dict[int, int]:
    """Every function's deepest nesting, by the line it starts on; raises SyntaxError on code that is not Python."""
    found = (n for n in ast.walk(ast.parse(source)) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))
    return {node.lineno: depth(node) for node in found}
