"""The calls a frontend makes to its backend (E11-F7-02), read from the tokens of lib/arch_lexer.py: each with its
method, its path and the function it is made in.

- fetch(url, {method: "POST"}): GET when it names no method, ANY when the method is not a text it can read.
- axios.get(url), client.post(url), …: a method of HTTP on any object, when the path starts with /.
- A function of the project's own that wraps one of those (a client): `request(method, path)` whose request takes the
  whole path, or the part after a base, from a parameter. Each call of it is a call, with its arguments put in. A
  function whose parameter only fills a segment (`/items/${id}`) is itself the call.
A path is built from text, templates and + of them; a const of the same file that holds a text is put in, another name
is a parameter ({}), and an unknown name before the first / (a base URL from the environment) is left out.

What it cannot see: a URL built in another function than the request, an object passed as the request (axios(config)),
a generated client whose paths are not in the source, and a wrapper exported as default.
"""

import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_lexer

HTTP = {"get", "post", "put", "patch", "delete", "head", "options"}
OPEN, CLOSE = set("([{"), set(")]}")
STARTERS = {"const", "let", "var", "function", "export", "import", "class"}
PLACEHOLDER = re.compile(r"\$\{([^}]*)\}")
END = arch_lexer.Token("punct", ";", sys.maxsize)  # what follows the last token
PARAMETER = object()  # a parameter's place in a path, while finding out whether a function wraps a request


class Decl(NamedTuple):
    """A declaration: its name, its parameters (None when it is no function), its tokens and whether it is top-level."""

    name: str
    params: list[str] | None
    start: int
    end: int
    top: bool


class Code(NamedTuple):
    """One file as the calls are read from it."""

    module: str
    toks: list
    decls: list[Decl]
    consts: dict


class Site(NamedTuple):
    """A request in the code: the token it is at, its path's tokens and its method's tokens (None: GET)."""

    at: int
    path: list
    method: list | None


class Wrapper(NamedTuple):
    """A function of the project's own around a request: its parameters, the request's path and method tokens, and
    the consts of its file."""

    params: list[str]
    path: list
    method: list | None
    consts: dict


# Brackets


def delta(t) -> int:
    """How a token changes the bracket depth."""
    return (t.value in OPEN) - (t.value in CLOSE) if t.kind == "punct" else 0


def depths(toks: list) -> list[int]:
    """The bracket depth before each token."""
    out, depth = [], 0
    for t in toks:
        out.append(depth)
        depth += delta(t)
    return out


def matching(toks: list, at: int) -> int:
    """The index of the bracket that closes the one at `at` (or the end)."""
    depth = 0
    for j in range(at, len(toks)):
        depth += delta(toks[j])
        if depth == 0:
            return j
    return len(toks)


def split(toks: list) -> list[list]:
    """Tokens split at the commas of their own depth."""
    pieces, current, depth = [], [], 0
    for t in toks:
        if depth == 0 and t.kind == "punct" and t.value == ",":
            pieces.append(current)
            current = []
            continue
        depth += delta(t)
        current.append(t)
    return [*pieces, current] if current else pieces


def arguments(toks: list, at: int) -> list[list]:
    """The arguments of the call whose ( is at `at`, as token lists."""
    return split(toks[at + 1 : matching(toks, at)])


# Declarations


def _params(toks: list, at: int) -> list[str]:
    """The plain parameter names in the ( … ) at `at` (a destructured one has none)."""
    pieces = [p[1:] if p[0].value == "..." else p for p in arguments(toks, at)]
    return [p[0].value for p in pieces if p and p[0].kind == "name"]


def _ends_statement(toks: list, j: int, start: int) -> bool:
    t = toks[j]
    if t.kind == "punct":
        return t.value == ";"
    return t.kind == "name" and t.value in STARTERS and j > start and toks[j - 1].line < t.line


def _end(toks: list, start: int) -> int:
    """Where a declaration that starts at `start` ends: a ; at its depth, a bracket closing around it, or the next
    statement on a new line."""
    depth = 0
    for j in range(start, len(toks)):
        depth += delta(toks[j])
        if depth < 0 or (depth == 0 and _ends_statement(toks, j, start)):
            return j
    return len(toks)


def _arrow(toks: list, close: int) -> bool:
    """Whether => follows the ) at close (after a return type, if any), before the statement ends."""
    for t in toks[close + 1 : close + 16]:
        if t.value in ("=>", ";", "="):
            return t.value == "=>"
    return False


def _keyword_params(toks: list, at: int) -> list[str] | None:
    """function (a, b) or function name(a, b)."""
    paren = next((k for k in range(at, at + 3) if k < len(toks) and toks[k].value == "("), None)
    return None if paren is None else _params(toks, paren)


def _arrow_params(toks: list, at: int) -> list[str] | None:
    """(a, b) => …, or None when the brackets hold an expression."""
    return _params(toks, at) if _arrow(toks, matching(toks, at)) else None


def _single_param(toks: list, at: int) -> list[str] | None:
    """a => …, or None for any other value."""
    window = toks[at : at + 2]
    return [window[0].value] if window[0].kind == "name" and window[-1].value == "=>" else None


FUNCTIONS = {"function": _keyword_params, "(": _arrow_params}  # how a function value starts; else a => or no function


def _function_params(toks: list, at: int) -> list[str] | None:
    """The parameters of the function a value starts at `at`: (a, b) =>, a =>, function (a, b); None for no function."""
    at += at < len(toks) and toks[at].value == "async"
    if at >= len(toks):
        return None
    return FUNCTIONS.get(toks[at].value, _single_param)(toks, at)


def _declaration(toks: list, j: int) -> tuple | None:
    """(name, parameters, end) of a declaration at j, or None."""
    t, name = toks[j], toks[j + 1]
    if t.kind != "name" or name.kind != "name":
        return None
    if t.value == "function":
        return name.value, _params(toks, j + 2), _end(toks, j + 2)
    if t.value in ("const", "let", "var") and toks[j + 2 : j + 3] and toks[j + 2].value == "=":
        return name.value, _function_params(toks, j + 3), _end(toks, j + 3)
    return None


def declarations(toks: list) -> list[Decl]:
    """Every function and const declaration: function f(…), const f = (…) =>, const f = function (…), const x = …."""
    depth = depths(toks)
    found = ((j, _declaration(toks, j)) for j in range(len(toks) - 1))
    return [Decl(d[0], d[1], j, d[2], depth[j] == 0) for j, d in found if d]


def _const(toks: list, j: int) -> tuple | None:
    name, eq, value, after = toks[j + 1 : j + 5]
    plain = value.kind == "string" or (value.kind == "template" and "${" not in value.value)
    ends = after.value == ";" or after.line > value.line
    return (name.value, value.value) if toks[j].value == "const" and eq.value == "=" and plain and ends else None


def consts(toks: list) -> dict:
    """The top-level consts of a file that hold one text: const BASE = "/api"."""
    depth, padded = depths(toks), [*toks, END]
    found = (_const(padded, j) for j in range(len(toks) - 3) if depth[j] == 0)
    return dict(f for f in found if f)


def enclosing(decls: list[Decl], at: int) -> list[Decl]:
    """The declarations around a token, the outermost first."""
    return [d for d in decls if d.start <= at < d.end]


def top_name(decls: list[Decl], at: int) -> str:
    return next((d.name for d in enclosing(decls, at) if d.top), "")


# Paths and methods


def _template(text: str, env: dict) -> list:
    pieces = PLACEHOLDER.split(text)
    return [env.get(p.strip()) if k % 2 else p for k, p in enumerate(pieces) if p or k % 2]


def parts(toks: list, env: dict) -> list:
    """The pieces of a text built of strings, templates and names joined with +: a piece is None when unknown."""
    out = []
    for k, t in enumerate(toks):
        if t.kind == "string":
            out.append(t.value)
        elif t.kind == "template":
            out += _template(t.value, env)
        elif t.kind == "name" and (k == 0 or toks[k - 1].value == "+"):
            out.append(env.get(t.value))
    return out


def _known(found: list) -> str | None:
    return "".join(p if p is not None else "{}" for p in found) if any(p is not None for p in found) else None


def value(toks: list, env: dict) -> str | None:
    """A text as far as it is known: unknown pieces as {}; None when nothing of it is known."""
    return _known(parts(toks, env))


def url(found: list) -> str | None:
    """A request's path from its pieces: a leading unknown (a base URL) left out, other unknowns as {}, the host of
    an absolute URL left out; None when it is no path."""
    while len(found) > 1 and found[0] is None and str(found[1]).startswith("/"):
        found = found[1:]
    text = re.sub(r"^https?://[^/]+", "", _known(found) or "")
    return text if text.startswith("/") else None


def _method_key(options: list) -> int | None:
    """Where the key method is in an options object: a name or text right after { or ,."""
    keys = (k for k in range(1, len(options)) if options[k - 1].value in ("{", ","))
    return next((k for k in keys if options[k].value == "method"), None)


def method_tokens(options: list | None) -> list | None:
    """The tokens of the method in a fetch options object: method: "POST" or a shorthand method; None when none."""
    if not options:
        return None
    key = _method_key(options)
    if key is None:
        return None if options[0].value == "{" else [options[0]]
    rest = options[key + 1 :]
    return (split(rest[1:]) or [[]])[0] if rest and rest[0].value == ":" else [options[key]]


def method_of(toks: list | None, env: dict) -> str:
    """GET when there are no method tokens, the method when its text is known, else ANY."""
    if toks is None:
        return "GET"
    found = parts(toks, env)
    return "".join(found).upper() if found and None not in found else "ANY"


# Requests


def _site(toks: list, j: int) -> Site | None:
    t, before = toks[j], toks[j - 1].value if j else ""
    if t.kind != "name" or toks[j + 1].value != "(":
        return None
    args = [*arguments(toks, j + 1), [], []]
    if t.value == "fetch" and before != ".":
        return Site(j, args[0], method_tokens(args[1]))
    if t.value in HTTP and before == "." and j >= 2 and toks[j - 2].kind == "name":
        return Site(j, args[0], [t._replace(kind="string")])
    return None


def sites(toks: list) -> list[Site]:
    """Every fetch(…) and <object>.get/post/…(…) in a file."""
    found = (_site(toks, j) for j in range(len(toks) - 1))
    return [s for s in found if s]


def _wraps(path: list, params: list[str], env: dict) -> bool:
    """Whether a parameter gives a request its whole path, or the part after a base: then the function wraps it."""
    found = parts(path, {**env, **dict.fromkeys(params, PARAMETER)})
    after = [None, *found]
    return any(
        p is PARAMETER and not (isinstance(b, str) and b.endswith("/")) for b, p in zip(after, found, strict=False)
    )


def _call(code: Code, at: int, method: str, path: str) -> dict:
    return {
        "module": code.module,
        "in": top_name(code.decls, at),
        "method": method,
        "path": path,
        "line": code.toks[at].line,
    }


def requests(code: Code) -> tuple[list[dict], dict]:
    """A file's own requests: the calls (fetch, axios.get, …) and the wrappers (name → Wrapper)."""
    calls, wrappers = [], {}
    for site in sites(code.toks):
        around = reversed(enclosing(code.decls, site.at))
        owner = next((d for d in around if d.params and _wraps(site.path, d.params, code.consts)), None)
        if owner:
            wrappers[owner.name] = Wrapper(owner.params, site.path, site.method, code.consts)
            continue
        path = url(parts(site.path, code.consts))
        calls += [_call(code, site.at, method_of(site.method, code.consts), path)] if path else []
    return calls, wrappers


def _names(toks: list) -> set[str]:
    """The names a path's tokens use, in templates too."""
    found = {t.value for t in toks if t.kind == "name"}
    for t in toks:
        for expr in PLACEHOLDER.findall(t.value) if t.kind == "template" else []:
            found |= set(re.findall(r"[A-Za-z_$][\w$]*", expr))
    return found


def _through(code: Code, j: int, wrapper: Wrapper) -> dict | None:
    """The call a wrapper makes when it is called at j: its arguments put in; None when its path is not known."""
    args = arguments(code.toks, j + 1)
    given = {p: value(args[k], code.consts) if k < len(args) else None for k, p in enumerate(wrapper.params)}
    if any(given[p] is None for p in _names(wrapper.path) & set(given)):
        return None
    env = {**wrapper.consts, **given}
    path = url(parts(wrapper.path, env))
    return _call(code, j, method_of(wrapper.method, env), path) if path else None


def wrapped(code: Code, lookup) -> list[dict]:
    """The calls of a file through wrappers: lookup(name) gives the Wrapper a name calls, or None."""
    found = []
    for j in range(1, len(code.toks) - 1):
        t, before = code.toks[j], code.toks[j - 1].value
        called = t.kind == "name" and code.toks[j + 1].value == "(" and before not in (".", "function")
        wrapper = lookup(t.value) if called else None
        found += [c for c in [wrapper and _through(code, j, wrapper)] if c]
    return found
