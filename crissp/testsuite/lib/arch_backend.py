"""The backend map from the code (E11-F7-01): the Python modules of suites.json architecture.backend, their imports, their
functions, their layers and the HTTP endpoints they declare (lib/arch_endpoints.py), read with ast, never run.

A module's layer comes from suites.json architecture.layers first, then from the names of its file and folders (NAMES:
routes, api, views → route; services → service; domain, models → domain; repositories, db, crud → repository); a
module that declares an endpoint and has no other place is a route. Imports are resolved within the module's own folder
first (its dotted name from there, like Python's sys.path), then to the one module of that name in another folder;
what resolves nowhere is external (its top-level name). Findings: import cycles and layer breaches (RULES), and the
domain importing a web framework (WEB).

What it cannot see: imports made at run time (importlib, __import__) and names put on sys.path by hand when the same
module name lives in two folders.
"""

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_endpoints
import arch_graph
import cognitive

SKIP = {"node_modules", ".venv", "venv", "__pycache__", ".git", "dist", "build", "site-packages", ".tox", "coverage"}
NAMES = {
    **dict.fromkeys(
        ("routes", "route", "routers", "router", "api", "views", "endpoints", "controllers", "urls"), "route"
    ),
    **dict.fromkeys(("services", "service", "usecases"), "service"),
    **dict.fromkeys(("domain", "models", "model", "entities"), "domain"),
    **dict.fromkeys(
        ("repositories", "repository", "repo", "db", "crud", "dal", "database", "persistence"), "repository"
    ),
}
WEB = ("fastapi", "flask", "django", "starlette", "werkzeug", "aiohttp", "sanic", "tornado", "litestar")
FRAMEWORKS = ("fastapi", "flask", "django")  # the ones whose endpoints are read
RULES = {
    ("route", "repository"): "a route imports a repository directly: go through a service",
    ("service", "route"): "a service imports a route: the layers point the other way",
    ("domain", "route"): "the domain imports a route: the domain depends on nothing",
    ("domain", "service"): "the domain imports a service: the domain depends on nothing",
    ("domain", "repository"): "the domain imports a repository: the domain depends on nothing",
    ("repository", "route"): "a repository imports a route: the layers point the other way",
    ("repository", "service"): "a repository imports a service: the layers point the other way",
}


def is_test(rel: str) -> bool:
    """A test file, never a part: under tests/ or test/, test_*.py, *_test.py, conftest.py."""
    parts = rel.split("/")
    name = parts[-1]
    in_tests = any(p in ("tests", "test", "__tests__") for p in parts[:-1])
    return in_tests or name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


def walk(root: Path, base: str, suffixes: tuple, exclude: list[str]) -> list[str]:
    """The files under base with these suffixes, relative to the project, without vendored code and exclude's globs."""
    rules = [{"match": glob, "layer": "x"} for glob in exclude]
    found = []
    for path in sorted((root / base).rglob("*")):
        rel = path.relative_to(root).as_posix()
        if path.suffix in suffixes and not SKIP & set(rel.split("/")) and not arch_graph.layer_by_rule(rel, rules):
            found.append(rel)
    return found


def layer_of(rel: str, rules: list[dict]) -> str:
    return arch_graph.layer_by_rule(rel, rules) or arch_graph.layer_by_name(rel, NAMES) or "other"


def module_name(rel: str, base: str) -> tuple[str, bool]:
    """A file's dotted module name from its folder, and whether it is a package (__init__.py)."""
    parts = rel[len(base) :].strip("/").removesuffix(".py").split("/")
    package = parts[-1] == "__init__"
    return ".".join(parts[:-1] if package else parts), package


class Index:
    """The modules by dotted name: per folder, and over all folders."""

    def __init__(self) -> None:
        self.local, self.anywhere = {}, {}

    def add(self, base: str, name: str, rel: str) -> None:
        self.local[(base, name)] = rel
        self.anywhere.setdefault(name, []).append(rel)

    def find(self, base: str, name: str) -> str | None:
        found = self.anywhere.get(name, [])
        return self.local.get((base, name)) or (found[0] if len(found) == 1 else None)

    def resolve(self, base: str, dotted: str) -> str | None:
        """The module a dotted import names: the longest dotted prefix that is a module."""
        parts = dotted.split(".")
        for end in range(len(parts), 0, -1):
            found = self.find(base, ".".join(parts[:end]))
            if found:
                return found
        return None


def _absolute(node: ast.ImportFrom, name: str, package: bool) -> str | None:
    """The absolute dotted base of a from-import; None when it climbs out of the folder."""
    if not node.level:
        return node.module
    parts = name.split(".") if package or not name else name.split(".")[:-1]
    if node.level - 1 > len(parts):
        return None
    base = parts[: len(parts) - node.level + 1]
    return ".".join([*base, *([node.module] if node.module else [])])


def _import(node: ast.Import, name: str, package: bool) -> list[tuple]:
    """import a.b (binds a) and import a.b as c (binds c to a.b): (local name, bound to, imported, absolute)."""
    found = []
    for alias in node.names:
        top = alias.name.split(".")[0]
        found.append((alias.asname or top, alias.name if alias.asname else top, alias.name, True))
    return found


def _from(node: ast.ImportFrom, name: str, package: bool) -> list[tuple]:
    """from a import b, from . import b: (local name, bound to, imported, absolute)."""
    base = _absolute(node, name, package)
    found = []
    for alias in node.names if base else []:
        dotted = base if alias.name == "*" else f"{base}.{alias.name}"
        found.append((alias.asname or alias.name, dotted, dotted, not node.level))
    return found


IMPORTS = {ast.Import: _import, ast.ImportFrom: _from}


def imports(tree: ast.AST, name: str, package: bool) -> tuple[dict, list[tuple[str, bool]]]:
    """A module's imports: the names they bind (local name → dotted) and what they import (dotted, absolute or not)."""
    found = [
        one for node in ast.walk(tree) if type(node) in IMPORTS for one in IMPORTS[type(node)](node, name, package)
    ]
    return {local: bound for local, bound, _, _ in found}, [(dotted, absolute) for _, _, dotted, absolute in found]


def _parsed(root: Path, rel: str, problems: list[str]) -> tuple[ast.AST | None, str]:
    source = (root / rel).read_text(errors="replace")
    try:
        return ast.parse(source), source
    except SyntaxError as e:
        problems.append(f"{rel}: line {e.lineno}: {e.msg}")
        return None, source


def _functions(source: str) -> list[dict]:
    return [
        {"name": f["function"], "line": f["line"], "end": f["end"], "cognitive": f["cognitive"]}
        for f in cognitive.functions(source)
    ]


def _resolved(index: Index, base: str, imported: list[tuple[str, bool]]) -> tuple[set, list[str]]:
    """The modules the imports resolve to, and the top-level names of the absolute ones that resolve nowhere."""
    found = {dotted: index.resolve(base, dotted) for dotted, _ in imported}
    external = sorted({dotted.split(".")[0] for dotted, absolute in imported if absolute and not found[dotted]})
    return {r for r in found.values() if r}, external


def read(
    root: Path, rel: str, base: str, index: Index, *, problems: list[str]
) -> tuple[dict, "arch_endpoints.Declarations"]:
    """One module of the map, and the endpoints it declares."""
    name, package = module_name(rel, base)
    tree, source = _parsed(root, rel, problems)
    tree = tree or ast.Module(body=[], type_ignores=[])
    bindings, imported = imports(tree, name, package)
    internal, external = _resolved(index, base, imported)
    framework = next((f for f in FRAMEWORKS if f in external), "")
    declared = arch_endpoints.Declarations(name, bindings, framework == "django").read(tree)
    module = {
        "id": rel,
        "name": name,
        "language": "python",
        "imports": sorted(internal - {rel}),
        "external": external,
        "functions": _functions(source) if tree.body else [],
        "framework": framework,
    }
    return module, declared


def _findings(modules: list[dict]) -> list[dict]:
    edges = {m["id"]: m["imports"] for m in modules}
    found = [
        {
            "kind": "cycle",
            "parts": cycle,
            "what": f"an import cycle: {len(cycle)} modules import each other, round about",
        }
        for cycle in arch_graph.cycles(edges)
    ]
    found += arch_graph.breaches(modules, RULES)
    for m in modules:
        for web in [w for w in WEB if w in m["external"]] if m["layer"] == "domain" else []:
            found.append(
                {"kind": "layer", "parts": [m["id"], web], "what": f"the domain imports the web framework {web}"}
            )
    return found


def _sources(root: Path, conf: dict) -> list[tuple[str, str]]:
    """(folder, file) of every module: the Python of architecture.backend, without its tests."""
    bases = [b.strip("/") for b in conf["backend"] if (root / b).is_dir()]
    return [(b, rel) for b in bases for rel in walk(root, b, (".py",), conf["exclude"]) if not is_test(rel)]


def backend(root: Path, conf: dict) -> dict:
    """The backend map of suites.json architecture (conf): modules, endpoints, findings and the files it could not read."""
    sources, index, problems = _sources(root, conf), Index(), []
    for base, rel in sources:
        index.add(base, module_name(rel, base)[0], rel)
    read_all = [read(root, rel, base, index, problems=problems) for base, rel in sources]
    endpoints = arch_endpoints.endpoints([(m["id"], d, m["framework"]) for m, d in read_all])
    serving = {e["module"] for e in endpoints}
    modules = []
    for module, _ in read_all:
        layer = layer_of(module["id"], conf["layers"])
        module["layer"] = "route" if layer == "other" and module["id"] in serving else layer
        modules.append(module)
    return {"modules": modules, "endpoints": endpoints, "findings": _findings(modules), "problems": problems}
