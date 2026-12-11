"""The frontend map from the code (E11-F7-02): the TypeScript and JavaScript modules of suites.json
architecture.frontend, their imports, the components each renders, the routes (lib/arch_routes.py) and the calls to
the backend (lib/arch_calls.py), read with crissp's own tokenizer (lib/arch_lexer.py, its limits are stated there).

A module's layer comes from suites.json architecture.layers first, then from a hook's name (useItems.ts), then from the
names of its file and folders (NAMES: pages, screens, views → screen; components → component; hooks → hook; stores,
state → store; api, client, services → api); a module that is a route's screen and has no other place is a screen.
Imports: relative ones and @/… or ~/… (the frontend's src/) resolve to modules (a folder to its index); a bare one is
external (its package); an asset (./logo.svg) is neither. Findings: import cycles, layer breaches (RULES) and a screen
or a component that calls the backend itself (DIRECT).
"""

import posixpath
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_backend
import arch_calls
import arch_graph
import arch_lexer
import arch_routes

SUFFIXES = (".tsx", ".ts", ".jsx", ".js", ".mjs", ".cjs")
LANGUAGE = {".ts": "typescript", ".tsx": "typescript"}  # the others: javascript
NAMES = {
    **dict.fromkeys(("pages", "page", "screens", "screen", "views", "routes"), "screen"),
    **dict.fromkeys(("components", "component", "ui", "widgets"), "component"),
    **dict.fromkeys(("hooks",), "hook"),
    **dict.fromkeys(("stores", "store", "state", "slices", "redux", "context", "contexts"), "store"),
    **dict.fromkeys(("api", "client", "clients", "services", "http", "queries"), "api"),
}
HOOK = re.compile(r"use[A-Z]\w*")
RULES = {
    ("component", "screen"): "a component imports a screen: screens are built from components",
    ("hook", "screen"): "a hook imports a screen: the layers point the other way",
    ("hook", "component"): "a hook imports a component: the layers point the other way",
    ("store", "screen"): "a store imports a screen: the layers point the other way",
    ("store", "component"): "a store imports a component: the layers point the other way",
    ("api", "screen"): "the API client imports a screen: it depends on nothing of the UI",
    ("api", "component"): "the API client imports a component: it depends on nothing of the UI",
    ("api", "hook"): "the API client imports a hook: it depends on nothing of the UI",
}
DIRECT = {
    "screen": "a screen calls the backend itself: go through the API client",
    "component": "a component calls the backend itself: go through the API client",
}
TESTS = {"__tests__", "tests", "test", "e2e", "cypress"}
DECLARED = {"const", "let", "var", "function", "class", "default", "interface", "enum", "async", "abstract", "declare"}


def is_test(rel: str) -> bool:
    parts = rel.split("/")
    return bool(TESTS & set(parts[:-1])) or ".test." in parts[-1] or ".spec." in parts[-1]


def layer_of(rel: str, rules: list[dict]) -> str:
    stem = rel.rsplit("/", 1)[-1].split(".")[0]
    hook = "hook" if HOOK.fullmatch(stem) else None
    return arch_graph.layer_by_rule(rel, rules) or hook or arch_graph.layer_by_name(rel, NAMES) or "other"


def _bound(t, inside: bool) -> list[tuple[str, str]]:
    """The name one token of an import binds: itself in braces, the module's default outside them."""
    return [(t.value, t.value if inside else "default")] if t.kind == "name" and t.value not in ("type", "from") else []


def _clause(clause: list) -> list[tuple[str, str]]:
    """The names an import binds: (local name, the name it has in its module: default, * or its own)."""
    values, bound, inside, k = [t.value for t in clause], [], False, 0
    while k < len(clause):
        if values[k + 1 : k + 2] == ["as"] and k + 2 < len(clause):
            bound.append((values[k + 2], values[k]))
            k += 3
            continue
        inside = values[k] == "{" or (inside and values[k] != "}")
        bound += _bound(clause[k], inside)
        k += 1
    return bound


def _import(toks: list, j: int) -> tuple | None:
    """import … from "x", import "x", import("x")."""
    after = toks[j + 1] if j + 1 < len(toks) else None
    if after is None or after.value == ".":
        return None
    if after.value == "(":
        return (toks[j + 2].value, []) if j + 2 < len(toks) and toks[j + 2].kind == "string" else None
    end = next((k for k in range(j + 1, min(j + 60, len(toks))) if toks[k].kind == "string"), None)
    return None if end is None else (toks[end].value, _clause(toks[j + 1 : end]))


def _export(toks: list, j: int) -> tuple | None:
    """export … from "x" (a re-export binds nothing here)."""
    if j + 1 >= len(toks) or toks[j + 1].value in DECLARED:
        return None
    for k in range(j + 1, min(j + 60, len(toks) - 1)):
        if toks[k].value == "from" and toks[k + 1].kind == "string":
            return toks[k + 1].value, []
        if toks[k].value in (";", "=", "("):
            return None
    return None


def _require(toks: list, j: int) -> tuple | None:
    """require("x")."""
    ok = j + 2 < len(toks) and toks[j + 1].value == "(" and toks[j + 2].kind == "string"
    return (toks[j + 2].value, []) if ok and not (j and toks[j - 1].value == ".") else None


STATEMENTS = {"import": _import, "export": _export, "require": _require}


def statements(toks: list) -> list[tuple[str, list]]:
    """Every import of a file: (what it names, the names it binds)."""
    found = [STATEMENTS[t.value](toks, j) for j, t in enumerate(toks) if t.kind == "name" and t.value in STATEMENTS]
    return [f for f in found if f]


def _candidates(stem: str) -> list[str]:
    bare = stem.rsplit(".", 1)[0] if stem.endswith(SUFFIXES) else stem
    return [stem, *(bare + s for s in SUFFIXES), *(f"{bare}/index{s}" for s in SUFFIXES)]


def resolve(spec: str, rel: str, base: str, files: set) -> tuple[str, str] | None:
    """What an import names: ("module", its file), ("external", its package), or None (an asset, a missing file)."""
    if spec.startswith("."):
        stem = posixpath.normpath(posixpath.join(posixpath.dirname(rel), spec))
    elif spec[:2] in ("@/", "~/"):
        stem = f"{base}/src/{spec[2:]}"
    else:
        parts = spec.split("/")
        return "external", "/".join(parts[:2] if spec.startswith("@") else parts[:1])
    return next((("module", c) for c in _candidates(stem) if c in files), None)


class Source:
    """One file of the frontend as read: its tokens, imports, declarations, consts and its own requests."""

    def __init__(self, root: Path, rel: str, base: str, files: set) -> None:
        self.rel, self.files = rel, files
        self.toks = arch_lexer.tokens((root / rel).read_text(errors="replace"), jsx=not rel.endswith(".ts"))
        found = [(resolve(spec, rel, base, files), bound) for spec, bound in statements(self.toks)]
        self.imported = [(target, bound) for target, bound in found if target]
        self.bindings = {local: (target, original) for (_, target), bound in self.imported for local, original in bound}
        self.code = arch_calls.Code(rel, self.toks, arch_calls.declarations(self.toks), arch_calls.consts(self.toks))
        self.calls, self.wrappers = arch_calls.requests(self.code)

    def module_of(self, name: str) -> str | None:
        """The module a name used here comes from (Admin.Page: Admin's), when it is one of the project's."""
        target, _ = self.bindings.get(name.split(".")[0], (None, None))
        return target if target in self.files else None

    def target(self, name: str) -> tuple[str, str]:
        """(module, name) of a function called here: where it is imported from, else this file."""
        target, original = self.bindings.get(name, (self.rel, name))
        return target, original

    def uses(self) -> dict:
        """What this file takes from each module it imports: the names, or * for all of it."""
        uses = {}
        for (kind, target), bound in self.imported:
            if kind == "module" and target != self.rel:
                uses.setdefault(target, set()).update([o for _, o in bound] or ["*"])
        return {k: sorted(v) for k, v in sorted(uses.items())}

    def renders(self) -> list[str]:
        """The project's modules whose components this file renders (<ItemList />)."""
        rendered = {self.module_of(t.value) for t in self.toks if t.kind == "jsx" and t.value[:1].isupper()}
        return sorted(rendered - {None, self.rel})

    def functions(self) -> list[dict]:
        """The top-level functions: components, hooks, the API client's calls."""
        decls = self.code.decls
        return [{"name": d.name, "line": self.toks[d.start].line} for d in decls if d.top and d.params is not None]

    def imports(self, kind: str) -> list[str]:
        return sorted({t for (k, t), _ in self.imported if k == kind} - {self.rel})

    def module(self, layers: list[dict]) -> dict:
        return {
            "id": self.rel,
            "language": LANGUAGE.get(posixpath.splitext(self.rel)[1], "javascript"),
            "layer": layer_of(self.rel, layers),
            "imports": self.imports("module"),
            "external": self.imports("external"),
            "renders": self.renders(),
            "uses": self.uses(),
            "functions": self.functions(),
        }

    def routes(self) -> list[dict]:
        found = arch_routes.jsx_routes(self.toks) + arch_routes.object_routes(self.toks, arch_calls.matching)
        return [{**r, "screen": self.module_of(r["component"]) or self.rel, "module": self.rel} for r in found]


def _sources(root: Path, conf: dict) -> list[Source]:
    bases = [b.strip("/") for b in conf["frontend"] if (root / b).is_dir()]
    found = [
        (b, rel)
        for b in bases
        for rel in arch_backend.walk(root, b, SUFFIXES, conf["exclude"])
        if not is_test(rel) and not rel.endswith(".d.ts")
    ]
    files = {rel for _, rel in found}
    return [Source(root, rel, b, files) for b, rel in found]


def _findings(modules: list[dict], calls: list[dict]) -> list[dict]:
    found = arch_graph.structure(modules, RULES)
    layer = {m["id"]: m["layer"] for m in modules}
    for call in calls:
        what = DIRECT.get(layer[call["module"]])
        if what:
            found.append({"kind": "layer", "parts": [call["module"], f"{call['method']} {call['path']}"], "what": what})
    return found


def _screens(modules: list[dict], routes: list[dict]) -> list[dict]:
    """A route's screen is a screen when it has no other place."""
    screens = {r["screen"] for r in routes}
    for m in modules:
        m["layer"] = "screen" if m["layer"] == "other" and m["id"] in screens else m["layer"]
    return modules


def _lookup(source: Source, wrappers: dict):
    """The wrapper a name called in source is, or None."""

    def lookup(name: str):
        return wrappers.get(source.target(name))

    return lookup


def frontend(root: Path, conf: dict) -> dict:
    """The frontend map of suites.json architecture (conf): modules, routes, calls and findings."""
    sources = _sources(root, conf)
    wrappers = {(s.rel, name): w for s in sources for name, w in s.wrappers.items()}
    calls = []
    for s in sources:
        calls += s.calls + arch_calls.wrapped(s.code, _lookup(s, wrappers))
    routes = [r for s in sources for r in s.routes()]
    modules = _screens([s.module(conf["layers"]) for s in sources], routes)
    return {"modules": modules, "routes": routes, "calls": calls, "findings": _findings(modules, calls)}
