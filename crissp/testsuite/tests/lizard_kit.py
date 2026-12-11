"""A stand-in for lizard that also measures crissp's planted knots (lib/canary.py) as the real one does: the helper the
hook, check and touch tests share, so no test makes a real lizard run (E11-F3-02)."""

import ast
from pathlib import Path

PLANTED = {"name": "knot", "line": 1, "end": 40, "ccn": 20, "nloc": 40, "params": 1}


def planted(measure):
    """measure (files → their functions) for the code; the planted knots at complexity 20, as lizard sees them."""
    return lambda files: {
        p: [PLANTED] if p.startswith("crissp-canary/") else measure({p: t})[p] for p, t in files.items()
    }


BRANCHES = (ast.If, ast.For, ast.While, ast.BoolOp, ast.IfExp)


def _rows(text: str) -> list[dict]:
    """A small lizard for Python: complexity 1 + the branches, length its lines, its parameters; names as lizard gives
    them (a method by its own name, a nested function as outer.inner)."""
    found = []

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef):
                name = prefix + child.name
                ccn = 1 + sum(isinstance(n, BRANCHES) for n in ast.walk(child))
                nloc = child.end_lineno - child.lineno + 1
                found.append(
                    {
                        "name": name,
                        "line": child.lineno,
                        "end": child.end_lineno,
                        "ccn": ccn,
                        "nloc": nloc,
                        "params": len(child.args.args),
                    }
                )
                walk(child, name + ".")
            else:
                walk(child, prefix)

    walk(ast.parse(text), "")
    return found


def _python_lizard(files: dict[str, str]) -> dict[str, list[dict]]:
    return {path: _rows(text) if path.endswith(".py") else [] for path, text in files.items()}  # Python only


python_lizard = planted(_python_lizard)  # Python measured, the knots planted


def _csv(path: str, r: dict) -> str:
    """One line of lizard --csv: nloc, ccn, token, param, length, location, file, function, long_name, start, end."""
    where = f"{r['name']}@{r['line']}-{r['end']}@{path}"
    sizes = f"{r['nloc']},{r['ccn']},0,{r['params']},{r['nloc']}"
    return f'{sizes},"{where}","{path}","{r["name"]}","{r["name"]}()",{r["line"]},{r["end"]}'


def runner(argv: list[str], cwd) -> tuple[int, str, str]:
    """lib/quality.py's runner as the pinned lizard answers it (--csv), from the small lizard above: the Python files
    measured, the planted knots at complexity 20. Never a real lizard."""
    paths = argv[argv.index("--csv") + 1 :]
    texts = {p: "" if p.startswith("crissp-canary/") else (Path(cwd) / p).read_text() for p in paths}
    rows = [_csv(path, r) for path, found in python_lizard(texts).items() for r in found]
    return 0, "\n".join(rows) + "\n", ""
