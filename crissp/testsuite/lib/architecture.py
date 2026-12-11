"""The architecture map (E11-F7): the parts of the product, their layers, how they import each other and the HTTP
endpoints, drawn from the code, never by running it; written to results/architecture.json for the Architecture page and
the crissp tool complexity.

    python3 crissp/testsuite/lib/architecture.py                     map what suites.json architecture names
    python3 crissp/testsuite/lib/architecture.py --backend lib ...   map these folders instead (--backend and
                                                                     --frontend, repeatable)

The map (results/architecture.json):

    version    1
    backend    {modules: [{id, name, language, layer, imports, external, framework, tests, reached,
                           functions: [{name, line, end, cognitive, tests (only from the coverage per test)}]}],
                endpoints: [{id, method, path, handler, module, line, end, framework, callers: [module], tests}]}
    frontend   {modules: [{id, language, layer, imports, external, renders, uses: {module: [name]}, tests, reached,
                           functions: [{name, line}]}],
                routes: [{path, component, screen, module, line, tests}],
                calls: [{module, in, method, path, line, endpoint}]}  (endpoint: the id of the one it reaches, or null)
    flows      [{route, screen, modules, calls, endpoints}]: per screen, the modules it reaches through its imports, and
               the calls of those it uses (a named import takes only the calls made in that name), down to the endpoints
    tests      {source: coverage | imports, files: [test file]}: where the tests on the map come from
               (lib/arch_tests.py); a part's tests reach it itself, reached: the tests of the modules that import it
    findings   [{kind, parts, what}]: kind cycle (an import cycle), layer (a layer breach), unmatched-call (a call no
               endpoint answers), unused-endpoint (an endpoint no part of the frontend calls, when there is one),
               untested (a module no test reaches, an endpoint no test calls) or risky (a function over the complexity
               limit and fewer than two tests)
    problems   [text]: the files it could not read

Standard library only: lib/arch_backend.py reads Python with ast, lib/arch_frontend.py TypeScript and JavaScript with
crissp's own tokenizer (lib/arch_lexer.py, which states its limits).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_backend
import arch_frontend
import arch_graph
import arch_tests
import project

VERSION = 1


def link(calls: list[dict], endpoints: list[dict]) -> list[dict]:
    """Each call's endpoint (the same method, or ANY, and the same path) and each endpoint's callers; the calls no
    endpoint answers as findings."""
    for e in endpoints:
        e["callers"] = []
    found = []
    for call in calls:
        match = next((e for e in endpoints if arch_graph.answers(e, call["method"], call["path"])), None)
        call["endpoint"] = match["id"] if match else None
        if match:
            match["callers"] = sorted({*match["callers"], call["module"]})
            continue
        request = f"{call['method']} {call['path']}"
        what = f"{request} matches no endpoint of the backend"
        found.append({"kind": "unmatched-call", "parts": [call["module"], request], "what": what})
    return found


def unused(endpoints: list[dict]) -> list[dict]:
    """The endpoints no part of the frontend calls."""
    return [
        {
            "kind": "unused-endpoint",
            "parts": [e["module"], e["id"]],
            "what": f"{e['id']}: no part of the frontend calls it",
        }
        for e in endpoints
        if not e["callers"]
    ]


def _reached(screen: str, modules: dict) -> list[str]:
    """The modules a screen reaches through its imports, itself too."""
    edges = {rel: m["imports"] for rel, m in modules.items()}
    return sorted({screen, *arch_graph.closure(screen, edges)})


def _used_calls(screen: str, reached: list[str], modules: dict, calls: list[dict]) -> list[dict]:
    """The calls a screen's flow makes: all of the screen's own and of a module imported whole; of a module imported by
    name, only the calls made in those names."""
    names = {}
    for rel in reached:
        for target, taken in modules[rel]["uses"].items():
            names.setdefault(target, set()).update(taken)
    whole = {rel for rel in reached if rel == screen or names.get(rel, set()) & {"*", "default"}}
    return [
        c for c in calls if c["module"] in whole or (c["module"] in reached and c["in"] in names.get(c["module"], ()))
    ]


def flows(frontend: dict) -> list[dict]:
    """Per route: its screen, what the screen reaches, the calls it makes and the endpoints they reach."""
    modules = {m["id"]: m for m in frontend["modules"]}
    found = []
    for route in frontend["routes"]:
        reached = _reached(route["screen"], modules)
        calls = _used_calls(route["screen"], reached, modules, frontend["calls"])
        found.append(
            {
                "route": route["path"],
                "screen": route["screen"],
                "modules": reached,
                "calls": sorted({f"{c['method']} {c['path']}" for c in calls}),
                "endpoints": sorted({c["endpoint"] for c in calls if c["endpoint"]}),
            }
        )
    return found


def build(root: Path, conf: dict) -> dict:
    """The map of the project at root, of what conf (suites.json architecture) names."""
    backend = arch_backend.backend(root, conf)
    frontend = arch_frontend.frontend(root, conf)
    findings = backend["findings"] + frontend["findings"] + link(frontend["calls"], backend["endpoints"])
    findings += unused(backend["endpoints"]) if frontend["modules"] else []
    found = {
        "version": VERSION,
        "backend": {"modules": backend["modules"], "endpoints": backend["endpoints"]},
        "frontend": {"modules": frontend["modules"], "routes": frontend["routes"], "calls": frontend["calls"]},
        "flows": flows(frontend),
        "problems": backend["problems"],
    }
    found["findings"] = findings + arch_tests.attach(root, conf, found)
    return found


def _frontend_line(frontend: dict) -> list[str]:
    if not frontend["modules"]:
        return []
    unmatched = sum(1 for c in frontend["calls"] if not c["endpoint"])
    sizes = f"{len(frontend['modules'])} modules, {len(frontend['routes'])} routes, {len(frontend['calls'])} calls"
    return [f"frontend: {sizes} ({unmatched} matching no endpoint)"]


def summary(found: dict) -> list[str]:
    """What the map holds, in a few lines, and every finding."""
    backend = found["backend"]
    lines = [f"backend: {len(backend['modules'])} modules, {len(backend['endpoints'])} endpoints"]
    lines += _frontend_line(found["frontend"])
    source = "the coverage per test" if found["tests"]["source"] == "coverage" else "their imports"
    lines += [f"tests: {len(found['tests']['files'])} files, from {source}"]
    lines += [f"  {f['kind']}: {f['what']} ({', '.join(f['parts'])})" for f in found["findings"]]
    lines += [f"  not read: {p}" for p in found["problems"]]
    return lines


def _arguments(argv: list[str]) -> argparse.Namespace | None:
    parser = argparse.ArgumentParser(prog="architecture.py", description="The architecture map of the project.")
    parser.add_argument("--backend", action="append", help="a folder of the backend's Python (repeatable)")
    parser.add_argument("--frontend", action="append", help="a folder of the frontend's TypeScript (repeatable)")
    try:
        return parser.parse_args(argv[1:])
    except SystemExit:
        return None


def main(argv: list[str]) -> int:
    args = _arguments(argv)
    if args is None:
        return 2
    root = project.root()
    try:
        conf = project.load(root)["architecture"]
    except project.ConfigError as e:
        print(e, file=sys.stderr)
        return 1
    conf = {**conf, "backend": args.backend or conf["backend"], "frontend": args.frontend or conf["frontend"]}
    found = build(root, conf)
    out = project.results(root) / "architecture.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(found, indent=1) + "\n")
    print("\n".join([*summary(found), f"the map: {out.relative_to(root)}"]))
    return 0


if __name__ == "__main__":  # pragma: no cover — run as a script; main() is tested
    project.script(main)
