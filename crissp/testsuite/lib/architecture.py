"""The architecture map (E11-F7): the parts of the product, their layers, how they import each other and the HTTP
endpoints, drawn from the code, never by running it; written to results/architecture.json for the Architecture page and
the crissp tool complexity.

    python3 crissp/testsuite/lib/architecture.py                     map what suites.json architecture names
    python3 crissp/testsuite/lib/architecture.py --backend lib ...   map these folders instead (--backend, repeatable)

The map (results/architecture.json):

    version    1
    backend    {modules: [{id, name, language, layer, imports, external, functions, framework}],
                endpoints: [{id, method, path, handler, module, line, end, framework}]}
    findings   [{kind, parts, what}]: kind cycle (an import cycle) or layer (a layer breach)
    problems   [text]: the files it could not read

Standard library only (lib/arch_backend.py reads Python with ast).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arch_backend
import project

VERSION = 1


def build(root: Path, conf: dict) -> dict:
    """The map of the project at root, of what conf (suites.json architecture) names."""
    backend = arch_backend.backend(root, conf)
    return {
        "version": VERSION,
        "backend": {"modules": backend["modules"], "endpoints": backend["endpoints"]},
        "findings": backend["findings"],
        "problems": backend["problems"],
    }


def summary(found: dict) -> list[str]:
    """What the map holds, in a few lines, and every finding."""
    backend = found["backend"]
    lines = [f"backend: {len(backend['modules'])} modules, {len(backend['endpoints'])} endpoints"]
    lines += [f"  {f['kind']}: {f['what']} ({', '.join(f['parts'])})" for f in found["findings"]]
    lines += [f"  not read: {p}" for p in found["problems"]]
    return lines


def _arguments(argv: list[str]) -> argparse.Namespace | None:
    parser = argparse.ArgumentParser(prog="architecture.py", description="The architecture map of the project.")
    parser.add_argument("--backend", action="append", help="a folder of the backend's Python (repeatable)")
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
    conf = {**conf, "backend": args.backend or conf["backend"]}
    found = build(root, conf)
    out = project.results(root) / "architecture.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(found, indent=1) + "\n")
    print("\n".join([*summary(found), f"the map: {out.relative_to(root)}"]))
    return 0


if __name__ == "__main__":  # pragma: no cover — run as a script; main() is tested
    project.script(main)
