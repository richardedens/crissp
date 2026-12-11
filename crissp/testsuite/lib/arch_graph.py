"""The architecture map's graph work (E11-F7), the same for the backend and the frontend: layers by the names of folders
and files, import cycles, layer breaches, and URL paths matched whatever their parameter style.

Pure functions: no file is read here.
"""

import fnmatch
import re

# A parameter in a URL path, in any style: {item_id} (FastAPI), <int:pk> (Flask, Django), :id (react-router, express),
# ${id} (a template literal) and a regex group (Django re_path).
PARAMETER = re.compile(r"^:\w+\??$|[{<(]")


def layer_by_name(rel: str, names: dict) -> str | None:
    """The layer the names in a path give, the innermost first: the file's name and its words (item_service →
    service), then its folders from the inside out; None when no name says it."""
    parts = rel.split("/")
    stem = parts[-1].rsplit(".", 1)[0]
    words = [stem, *reversed(re.split(r"[_.\-]", stem))]
    for name in [*words, *reversed(parts[:-1])]:
        if name in names:
            return names[name]
    return None


def layer_by_rule(rel: str, rules: list[dict]) -> str | None:
    """The layer suites.json gives a path (architecture.layers: a glob, or a folder/), the first rule that matches."""
    for rule in rules:
        match = rule["match"]
        if rel.startswith(match) if match.endswith("/") else fnmatch.fnmatch(rel, match):
            return rule["layer"]
    return None


def breaches(modules: list[dict], rules: dict) -> list[dict]:
    """The imports that cross the layers the wrong way: rules maps (from layer, to layer) to what is wrong."""
    layer = {m["id"]: m["layer"] for m in modules}
    found = []
    for module in modules:
        for target in module["imports"]:
            what = rules.get((module["layer"], layer[target]))
            if what:
                found.append({"kind": "layer", "parts": [module["id"], target], "what": what})
    return found


class _Tarjan:
    """Tarjan's strongly connected components: the parts of a graph that reach each other."""

    def __init__(self, edges: dict) -> None:
        self.edges, self.index, self.low, self.stack, self.on, self.found = edges, {}, {}, [], set(), []

    def visit(self, node: str) -> None:
        self.index[node] = self.low[node] = len(self.index)
        self.stack.append(node)
        self.on.add(node)
        for target in self.edges.get(node, []):
            if target not in self.index:
                self.visit(target)
                self.low[node] = min(self.low[node], self.low[target])
            elif target in self.on:
                self.low[node] = min(self.low[node], self.index[target])
        if self.low[node] == self.index[node]:
            self.pop(node)

    def pop(self, node: str) -> None:
        part = []
        while not part or part[-1] != node:
            part.append(self.stack.pop())
            self.on.discard(part[-1])
        if len(part) > 1:
            self.found.append(sorted(part))


def cycles(edges: dict) -> list[list[str]]:
    """The import cycles: every group of two or more parts that import each other, round about; sorted."""
    tarjan = _Tarjan(edges)
    for node in sorted(edges):
        if node not in tarjan.index:
            tarjan.visit(node)
    return sorted(tarjan.found)


def structure(modules: list[dict], rules: dict) -> list[dict]:
    """The findings of the import graph: its cycles, and the imports that cross the layers the wrong way (rules)."""
    found = [
        {
            "kind": "cycle",
            "parts": cycle,
            "what": f"an import cycle: {len(cycle)} modules import each other, round about",
        }
        for cycle in cycles({m["id"]: m["imports"] for m in modules})
    ]
    return found + breaches(modules, rules)


def segments(path: str) -> list[str]:
    """A URL path as its segments, without query or fragment, every parameter as {}."""
    path = re.split(r"[?#]", path, maxsplit=1)[0].strip("^$")
    return ["{}" if PARAMETER.search(s) else s for s in path.split("/") if s]


def same_path(one: str, other: str) -> bool:
    """Two URL paths name the same endpoint: the same segments, a parameter matching any one segment."""
    a, b = segments(one), segments(other)
    return len(a) == len(b) and all(x == y or "{}" in (x, y) for x, y in zip(a, b, strict=True))


def answers(endpoint: dict, method: str, path: str) -> bool:
    """Whether an endpoint answers a request: the same method (ANY on either side matches any) and the same path."""
    same_method = endpoint["method"] in (method, "ANY") or method == "ANY"
    return same_method and same_path(path, endpoint["path"])


def closure(start: str, edges: dict) -> list[str]:
    """What start reaches through the edges, round about, without start itself."""
    seen, todo = {start}, [start]
    while todo:
        for target in edges.get(todo.pop(), []):
            if target not in seen:
                seen.add(target)
                todo.append(target)
    return sorted(seen - {start})


def join(*paths: str) -> str:
    """URL paths joined: one slash between them, a leading slash, no trailing one."""
    parts = [s for path in paths for s in path.strip("^$").split("/") if s]
    return "/" + "/".join(parts)
