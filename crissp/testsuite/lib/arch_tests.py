"""The tests on the architecture map (E11-F7-03): which tests reach each module, endpoint, route and component, so a
part is only rewritten while you can see what proves it.

Where the tests come from:
- The coverage per test, when a step recorded it (results/coverage-*.json written with contexts, as pytest-cov's
  --cov-context=test gives them): a backend module gets every test that ran one of its lines, a function and an
  endpoint the tests that ran a line of theirs. Test ids are then the contexts' (tests/test_x.py::test_a).
- Otherwise, from the tests themselves: a Python test file (test_*.py, *_test.py in suites.json architecture.backend
  and architecture.tests) reaches the modules it imports and the module whose file it names ("lib/x.py"), and a test
  function reaches the endpoint it calls (client.get("/items/1"): its module too). A frontend test file
  (*.test.*, *.spec.*, __tests__/, e2e/) reaches the modules it imports, the route it visits (page.goto, cy.visit:
  its screen too) and the endpoints it calls.
A module a tested module imports, round about, is reached by those tests too ("reached"). Test ids are the file, or
file::test for a call.

Findings: untested (a module no test reaches, an endpoint no test calls) and risky (a part with a function over the
complexity limit, cognitive from lib/cognitive.py or the quality step's results/quality.json, and fewer than two tests).

What it cannot see: the frontend's coverage per test, and tests that load a module by a name they build at run time.
"""

import ast
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_backend
import arch_calls
import arch_frontend
import arch_graph
import arch_lexer
import limits
import project

VISITS = {"goto", "visit"}
COGNITIVE = limits.CRISSP["cognitive"].hard


def _python_test(rel: str) -> bool:
    name = rel.rsplit("/", 1)[-1]
    return name.startswith("test_") or name.endswith("_test.py")


def _found(root: Path, bases: list[str], suffixes: tuple, conf: dict, *, keep) -> list[str]:
    bases = [b.strip("/") for b in bases if (root / b).is_dir()]
    return sorted({rel for b in bases for rel in arch_backend.walk(root, b, suffixes, conf["exclude"]) if keep(rel)})


def test_files(root: Path, conf: dict) -> tuple[list[str], list[str]]:
    """The Python test files and the frontend's test files."""
    python = _found(root, [*conf["backend"], *conf["tests"]], (".py",), conf, keep=_python_test)
    frontend = _found(
        root, [*conf["frontend"], *conf["tests"]], arch_frontend.SUFFIXES, conf, keep=arch_frontend.is_test
    )
    return python, frontend


def base_of(rel: str, bases: list[str]) -> str:
    """The folder of bases a file is in, or ""."""
    return next((b.strip("/") for b in bases if rel.startswith(b.strip("/") + "/")), "")


# What a test reaches


def _path_text(node) -> str | None:
    """The text of a path argument: a string, or an f-string with {} for what it puts in."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def _requests(test_id: str, function) -> list[tuple[str, str, str]]:
    """The HTTP calls in a test function: (test id, method, path)."""
    found = []
    for node in ast.walk(function):
        call = node if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) else None
        if call and call.func.attr in arch_calls.HTTP and call.args:
            path = arch_calls.url([_path_text(call.args[0])])
            found += [(test_id, call.func.attr.upper(), path)] if path else []
    return found


def _test_functions(tree: ast.Module, rel: str) -> list[tuple[str, ast.AST]]:
    """The test functions of a file, also in its test classes, with their ids."""
    found = []
    for node in tree.body:
        inside = node.body if isinstance(node, ast.ClassDef) else [node]
        prefix = f"{rel}::{node.name}::" if isinstance(node, ast.ClassDef) else f"{rel}::"
        functions = [f for f in inside if isinstance(f, ast.FunctionDef | ast.AsyncFunctionDef)]
        found += [(prefix + f.name, f) for f in functions if f.name.startswith("test")]
    return found


def read_python(root: Path, rel: str) -> dict:
    """What a Python test file reaches: the modules it imports, the .py files it names, the calls of its tests."""
    try:
        tree = ast.parse((root / rel).read_text(errors="replace"))
    except SyntaxError:
        return {"imports": [], "files": [], "requests": []}
    _, imported = arch_backend.imports(tree, "", False)
    named = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    return {
        "imports": [dotted for dotted, _ in imported],
        "files": [name.removeprefix("./") for name in named if name.endswith(".py")],
        "requests": [r for test_id, f in _test_functions(tree, rel) for r in _requests(test_id, f)],
    }


def _visits(toks: list) -> list[str]:
    """The paths a frontend test visits: page.goto("/items"), cy.visit("/items")."""
    found = []
    for j in range(len(toks) - 2):
        if toks[j].value in VISITS and toks[j + 1].value == "(" and toks[j + 2].kind == "string":
            found.append(arch_calls.url([toks[j + 2].value]))
    return [v for v in found if v]


def read_frontend(root: Path, rel: str, base: str, files: set) -> dict:
    """What a frontend test file reaches: the modules it imports, the routes it visits, the endpoints it calls."""
    toks = arch_lexer.tokens((root / rel).read_text(errors="replace"), jsx=not rel.endswith(".ts"))
    targets = [arch_frontend.resolve(spec, rel, base, files) for spec, _ in arch_frontend.statements(toks)]
    calls = [
        (rel, arch_calls.method_of(s.method, {}), arch_calls.url(arch_calls.parts(s.path, {})))
        for s in arch_calls.sites(toks)
    ]
    return {
        "modules": [t for kind, t in filter(None, targets) if kind == "module"],
        "visits": _visits(toks),
        "requests": [c for c in calls if c[2]],
    }


# Coverage per test


def _coverage_file(path: Path) -> dict:
    try:
        return json.loads(path.read_text()).get("files", {})
    except (OSError, ValueError):
        return {}


def contexts(results: Path) -> dict[str, dict[int, set]]:
    """Per measured file, per line, the tests that ran it: from every results/coverage-*.json with contexts."""
    found = defaultdict(lambda: defaultdict(set))
    for path in sorted(results.glob("coverage-*.json")):
        for file, measured in _coverage_file(path).items():
            for line, names in (measured.get("contexts") or {}).items():
                found[file][int(line)].update(n.split("|")[0] for n in names if n)
    return {file: dict(lines) for file, lines in found.items()}


def covering(coverage: dict, module: str) -> dict[int, set]:
    """The tests per line of a module, its measured file matched by the end of its path."""
    same = (f for f in coverage if module == f or module.endswith("/" + f) or f.endswith("/" + module))
    return coverage.get(next(same, ""), {})


def between(lines: dict, start: int, end: int) -> set:
    return {test for line in range(start, end + 1) for test in lines.get(line, ())}


# On the map


class Reach:
    """The tests found per part: per module, per endpoint and per route (by its place in the list)."""

    def __init__(self, endpoints: list[dict], routes: list[dict]) -> None:
        self.endpoints, self.routes = endpoints, routes
        self.by_module, self.by_endpoint, self.by_route = defaultdict(set), defaultdict(set), defaultdict(set)

    def call(self, test: str, method: str, path: str) -> None:
        """A test calls an endpoint: the endpoint and its module are reached."""
        endpoint = next((e for e in self.endpoints if arch_graph.answers(e, method, path)), None)
        if endpoint:
            self.by_endpoint[endpoint["id"]].add(test)
            self.by_module[endpoint["module"]].add(test)

    def visit(self, test: str, path: str) -> None:
        """A test visits a route: the route and its screen are reached."""
        for k, route in enumerate(self.routes):
            if arch_graph.same_path(path, route["path"]):
                self.by_route[k].add(test)
                self.by_module[route["screen"]].add(test)


def _named(ids: list[str], name: str) -> str | None:
    """The one module whose file a test names (lib/x.py, x.py), or None."""
    matches = [i for i in ids if i == name or i.endswith("/" + name)]
    return matches[0] if len(matches) == 1 else None


def _python_reach(root: Path, conf: dict, found: dict, files: list[str], *, reach: Reach) -> None:
    modules = found["backend"]["modules"]
    index, ids = arch_backend.Index(), [m["id"] for m in modules]
    for m in modules:
        index.add(base_of(m["id"], conf["backend"]), m["name"], m["id"])
    for rel in files:
        test, base = read_python(root, rel), base_of(rel, conf["backend"])
        targets = {index.resolve(base, d) for d in test["imports"]} | {_named(ids, f) for f in test["files"]}
        for target in targets - {None}:
            reach.by_module[target].add(rel)
        for test_id, method, path in test["requests"]:
            reach.call(test_id, method, path)


def _frontend_reach(root: Path, conf: dict, found: dict, files: list[str], *, reach: Reach) -> None:
    modules = {m["id"] for m in found["frontend"]["modules"]}
    for rel in files:
        test = read_frontend(root, rel, base_of(rel, conf["frontend"]), modules)
        for target in test["modules"]:
            reach.by_module[target].add(rel)
        for visit in test["visits"]:
            reach.visit(rel, visit)
        for _, method, path in test["requests"]:
            reach.call(rel, method, path)


def _coverage_reach(found: dict, coverage: dict, reach: Reach) -> None:
    """The backend's tests from the coverage per test: per module, per function, per endpoint."""
    for m in found["backend"]["modules"]:
        lines = covering(coverage, m["id"])
        reach.by_module[m["id"]] |= {test for tests in lines.values() for test in tests}
        for f in m["functions"]:
            f["tests"] = sorted(between(lines, f["line"], f["end"]))
    for e in found["backend"]["endpoints"]:
        reach.by_endpoint[e["id"]] |= between(covering(coverage, e["module"]), e["line"], e["end"])


def _place(modules: list[dict], reach: Reach) -> None:
    """Each module's own tests, and the tests that reach it through the modules that import it."""
    edges = {m["id"]: m["imports"] for m in modules}
    reached = defaultdict(set)
    for m in modules:
        for target in arch_graph.closure(m["id"], edges) if reach.by_module[m["id"]] else []:
            reached[target] |= reach.by_module[m["id"]]
    for m in modules:
        m["tests"] = sorted(reach.by_module[m["id"]])
        m["reached"] = sorted(reached[m["id"]] - reach.by_module[m["id"]])


def _untested(modules: list[dict], endpoints: list[dict]) -> list[dict]:
    found = [
        {"kind": "untested", "parts": [m["id"]], "what": "no test reaches it"}
        for m in modules
        if not m["tests"] and not m["reached"]
    ]
    return found + [
        {"kind": "untested", "parts": [e["module"], e["id"]], "what": f"{e['id']}: no test calls it"}
        for e in endpoints
        if not e["tests"]
    ]


def _quality(results: Path) -> dict[str, set]:
    """The functions over the complexity limit per file, as the quality step measured them (results/quality.json)."""
    try:
        listed = json.loads((results / "quality.json").read_text()).get("complex", [])
    except (OSError, ValueError):
        return {}
    found = defaultdict(set)
    for c in listed:
        found[c["file"]].add(c["function"])
    return found


def _count(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def _risky(modules: list[dict], complex_functions: dict) -> list[dict]:
    """The parts with a function over the complexity limit and fewer than two tests."""
    found = []
    for m in modules:
        over = {f["name"] for f in m["functions"] if f.get("cognitive", 0) > COGNITIVE} | complex_functions.get(
            m["id"], set()
        )
        if over and len(m["tests"]) < 2:
            what = f"{_count(len(over), 'function')} over the complexity limit and {_count(len(m['tests']), 'test')}"
            found.append({"kind": "risky", "parts": [m["id"]], "what": what + ": the riskiest to touch"})
    return found


def attach(root: Path, conf: dict, found: dict) -> list[dict]:
    """Put the tests on the map (found: lib/architecture.py's), say where they came from, and return the findings."""
    python, frontend = test_files(root, conf)
    coverage = contexts(project.results(root))
    reach = Reach(found["backend"]["endpoints"], found["frontend"]["routes"])
    if coverage:
        _coverage_reach(found, coverage, reach)
    else:
        _python_reach(root, conf, found, python, reach=reach)
    _frontend_reach(root, conf, found, frontend, reach=reach)
    modules = found["backend"]["modules"] + found["frontend"]["modules"]
    _place(found["backend"]["modules"], reach)
    _place(found["frontend"]["modules"], reach)
    for e in found["backend"]["endpoints"]:
        e["tests"] = sorted(reach.by_endpoint[e["id"]])
    for k, route in enumerate(found["frontend"]["routes"]):
        route["tests"] = sorted(reach.by_route[k])
    found["tests"] = {"source": "coverage" if coverage else "imports", "files": sorted(python + frontend)}
    return _untested(modules, found["backend"]["endpoints"]) + _risky(modules, _quality(project.results(root)))
