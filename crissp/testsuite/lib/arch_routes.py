"""The routes of a React app (E11-F7-02): which component is the screen at which path, read from the tokens of
lib/arch_lexer.py.

- react-router's JSX: <Route path="items" element={<Items />} />, nested Routes (a child path is relative to its
  parent's), index routes and Component={Items}.
- Router objects: createBrowserRouter, createHashRouter, createMemoryRouter and useRoutes with
  [{path, element: <Items />, Component, index, children}].
A route with child routes is a layout around them, not a screen of its own: only the innermost routes are listed.

What it cannot see: routes built by a function, lazy routes (lazy: () => import(…)) and file-based routing (Next.js,
Remix): those screens are not on the map.
"""

ROUTERS = {"createBrowserRouter", "createHashRouter", "createMemoryRouter", "useRoutes"}


def join(parent: str, path: str) -> str:
    """A route's path under its parent's: absolute when it starts with /, else relative to it."""
    if path.startswith("/"):
        return path
    return parent.rstrip("/") + "/" + path if path else parent or "/"


def _component(attrs: dict) -> str | None:
    """The component of a <Route>: the first capitalised name in element={…} or Component={…}."""
    names = [n for key in ("element", "Component") if isinstance(attrs.get(key), list) for n in attrs[key]]
    return names[0] if names else None


def _frame(stack: list, path: str | None, component: str | None, *, line: int, route: bool) -> None:
    """A route opens inside the one on top of the stack: its path relative to that one's."""
    parent = stack[-1]["path"] if stack else ""
    if stack and route:
        stack[-1]["children"] = True
    full = parent if path is None else join(parent, path)
    stack.append({"path": full, "component": component, "line": line, "children": False, "route": route})


def _close(stack: list) -> list[dict]:
    """The route on top of the stack closes: a screen when it has a component and no child routes."""
    frame = stack.pop() if stack else None
    screen = frame and frame["route"] and frame["component"] and not frame["children"]
    return [{"path": frame["path"] or "/", "component": frame["component"], "line": frame["line"]}] if screen else []


def _jsx_path(attrs: dict) -> str | None:
    path = attrs.get("path")
    return path if isinstance(path, str) and not attrs.get("index") else None


def jsx_routes(toks: list) -> list[dict]:
    """The innermost <Route> elements with a component, with their full paths."""
    found, stack = [], []
    for t in toks:
        if t.value == "Route" and t.kind == "jsx":
            _frame(stack, _jsx_path(t.attrs), _component(t.attrs), line=t.line, route=True)
        elif t.value == "Route" and t.kind == "jsxend":
            found += _close(stack)
    return found


def _key(frame: dict, key: str, value) -> None:
    """One key of a route object, its value the token after the colon."""
    if key == "path" and value.kind == "string":
        frame.update(path=join(frame["path"], value.value), route=True)
    elif key == "index":
        frame["route"] = True
    elif (key == "element" and value.kind == "jsx") or (key == "Component" and value.kind == "name"):
        frame["component"] = value.value
    elif key == "children":
        frame["children"] = True


def _object_routes(toks: list) -> list[dict]:
    """The routes in the tokens of a router's argument: every {…} is a frame, a route when it says path or index."""
    found, stack = [], []
    for k, t in enumerate(toks):
        brace = t.value if t.kind == "punct" and t.value in ("{", "}") else None
        if brace == "{":
            _frame(stack, None, None, line=t.line, route=False)
        elif brace == "}":
            found += _close(stack)
        elif stack and _keyed(toks, k):
            _key(stack[-1], t.value, toks[k + 2])
    return found


def _keyed(toks: list, k: int) -> bool:
    """A key of an object at k: a name, a colon and its value."""
    return toks[k].kind == "name" and k + 2 < len(toks) and toks[k + 1].value == ":"


def object_routes(toks: list, matching) -> list[dict]:
    """The routes of every router object in a file: matching(toks, at) gives the index of the bracket closing at."""
    found = []
    for j, t in enumerate(toks[:-1]):
        if t.kind == "name" and t.value in ROUTERS and toks[j + 1].value == "(":
            found += _object_routes(toks[j + 2 : matching(toks, j + 1)])
    return found
