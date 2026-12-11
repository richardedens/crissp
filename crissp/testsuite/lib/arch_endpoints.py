"""The HTTP endpoints a Python backend declares (E11-F7-01), read from its syntax tree, never by running it.

- FastAPI: @app.get("/x"), @router.post(...), @router.api_route("/x", methods=[...]); APIRouter(prefix=...) and
  app.include_router(router, prefix=...), routers included in routers too.
- Flask: @app.route("/x", methods=[...]) (GET when none), @bp.get(...); Blueprint(url_prefix=...) and
  app.register_blueprint(bp, url_prefix=...).
- Django: path(), re_path() and url() in a module that imports django; include("app.urls") prefixes that module's
  urlpatterns. Its method is ANY: Django routes a path, not a method.

What it cannot see: a path built at run time (a variable, an f-string), a router made by a function of the project's
own, class-based routing (a Flask MethodView, Django REST framework routers). Those endpoints are missing from the map.
"""

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_graph

HTTP = {"get", "post", "put", "patch", "delete", "head", "options"}
ROUTES = {"route", "api_route"}  # a path with methods=[...]
FACTORIES = {"APIRouter": "prefix", "Blueprint": "url_prefix"}  # a router and where its prefix is
MOUNTS = {"include_router": "prefix", "register_blueprint": "url_prefix"}  # a router in another, and its prefix
DJANGO = {"path", "re_path", "url"}


def _text(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _keyword(call: ast.Call, name: str):
    return next((k.value for k in call.keywords if k.arg == name), None)


def _methods(call: ast.Call) -> list[str]:
    """methods=[...] of a route, GET when it names none."""
    value = _keyword(call, "methods")
    names = [_text(x) for x in value.elts] if isinstance(value, ast.List | ast.Tuple) else []
    return [n.upper() for n in names if n] or ["GET"]


def _route(decorator) -> tuple | None:
    """A route decorator as (the router it is on, its methods, its path), or None."""
    if not isinstance(decorator, ast.Call) or not isinstance(decorator.func, ast.Attribute):
        return None
    verb = decorator.func.attr
    path = _text(decorator.args[0]) if decorator.args else _text(_keyword(decorator, "path"))
    if path is None or verb not in HTTP | ROUTES or (path and not path.startswith("/")):
        return None
    methods = [verb.upper()] if verb in HTTP else _methods(decorator)
    return decorator.func.value, methods, path


class Declarations:
    """What one module declares: its routers and their prefixes, the routers it mounts in others, its endpoints. Every
    router is named by its dotted name (shop.routes.items.router), through the module's imports (bindings)."""

    def __init__(self, module: str, bindings: dict, django: bool) -> None:
        self.module, self.bindings, self.django = module, bindings, django
        self.routers, self.mounts, self.endpoints = {}, [], []

    def dotted(self, node) -> str | None:
        if isinstance(node, ast.Name):
            return self.bindings.get(node.id, f"{self.module}.{node.id}")
        if isinstance(node, ast.Attribute):
            base = self.dotted(node.value)
            return base and f"{base}.{node.attr}"
        return None

    def read(self, tree: ast.AST) -> "Declarations":
        visits = {
            ast.FunctionDef: self.function,
            ast.AsyncFunctionDef: self.function,
            ast.Assign: self.assign,
            ast.Call: self.call,
        }
        for node in ast.walk(tree):
            visit = visits.get(type(node))
            if visit:
                visit(node)
        return self

    def function(self, node) -> None:
        for decorator in node.decorator_list:
            route = _route(decorator)
            if route:
                router, methods, path = route
                self.add(self.dotted(router), methods, path, handler=node.name, lines=(node.lineno, node.end_lineno))

    def add(self, router: str | None, methods: list[str], path: str, *, handler: str, lines: tuple) -> None:
        for method in methods:
            self.endpoints.append(
                {"router": router, "method": method, "path": path, "handler": handler, "lines": lines}
            )

    def assign(self, node: ast.Assign) -> None:
        call = node.value
        if not isinstance(call, ast.Call) or not isinstance(node.targets[0], ast.Name):
            return
        factory = call.func.id if isinstance(call.func, ast.Name) else getattr(call.func, "attr", None)
        if factory in FACTORIES:
            prefix = _text(_keyword(call, FACTORIES[factory])) or ""
            self.routers[f"{self.module}.{node.targets[0].id}"] = prefix

    def call(self, node: ast.Call) -> None:
        verb = node.func.attr if isinstance(node.func, ast.Attribute) else None
        if verb in MOUNTS and node.args:
            prefix = _text(_keyword(node, MOUNTS[verb])) or ""
            self.mounts.append((self.dotted(node.args[0]), self.dotted(node.func.value), prefix))
        elif self.django and isinstance(node.func, ast.Name) and node.func.id in DJANGO:
            self.django_path(node)

    def django_path(self, node: ast.Call) -> None:
        path = _text(node.args[0]) if len(node.args) > 1 else None
        if path is None:
            return
        view, here = node.args[1], f"{self.module}.urlpatterns"
        included = view.func if isinstance(view, ast.Call) else None
        if isinstance(included, ast.Name) and included.id == "include" and view.args:
            child = _text(view.args[0]) or self.dotted(view.args[0])
            self.mounts.append((f"{child}.urlpatterns", here, path))
            return
        if included is not None:  # View.as_view(): the view is the class
            view = getattr(included, "value", included)
        self.add(here, ["ANY"], path, handler=ast.unparse(view), lines=(node.lineno, node.end_lineno))


def _full(router: str, routers: dict, parents: dict, seen: frozenset = frozenset()) -> str:
    """A router's full prefix: its parents' (where it is mounted, and with what prefix) and its own."""
    parent = parents.get(router)
    if parent is None or router in seen:
        return arch_graph.join(routers.get(router, ""))
    above = _full(parent[0], routers, parents, seen | {router})
    return arch_graph.join(above, parent[1], routers.get(router, ""))


def endpoints(declared: list[tuple[str, "Declarations", str]]) -> list[dict]:
    """Every module's endpoints with their full paths: declared holds (module id, its declarations, its framework)."""
    routers = {k: v for _, d, _ in declared for k, v in d.routers.items()}
    parents = {}
    for _, d, _ in declared:
        for child, parent, prefix in d.mounts:
            parents.setdefault(child, (parent, prefix))
    found = []
    for module, d, framework in declared:
        for e in d.endpoints:
            path = arch_graph.join(_full(e["router"], routers, parents), e["path"])
            found.append(
                {
                    "id": f"{e['method']} {path}",
                    "method": e["method"],
                    "path": path,
                    "handler": e["handler"],
                    "module": module,
                    "line": e["lines"][0],
                    "end": e["lines"][1],
                    "framework": framework,
                }
            )
    return found
