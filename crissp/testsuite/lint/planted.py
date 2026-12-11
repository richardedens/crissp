"""The lint configurations hold crissp's limits (E11-F1-03, E11-F1-04): code planted one over each limit is red, the
limit itself and a long flat test are green. lint.sh runs it with the real tools, so a rule that is missing, off or
looser than crissp/testsuite/lib/limits.py turns the lint step red. Dev-only: never in the package.

    planted.py own        crissp's own configuration (eslint.config.js and stylelint.config.mjs here)
    planted.py frontend   the frontend-lint kit a project's frontend is linted with (installed into crissp's cache)

The planted code is written from limits.py into a temporary folder and linted there; none of it is tracked.
Exit 0: every plant as expected; 1: one is not, or a tool could not run; 2: wrong arguments.
"""

import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import frontend_lint
import limits
import own_lint  # beside this file

LIMIT = {name: limit.hard for name, limit in limits.CRISSP.items()}
USAGE = "usage: planted.py own|frontend"


class Plant(NamedTuple):
    file: str
    source: str
    rule: str
    red: bool  # True: the rule must find it; False: it must not


def repeated(line: str, n: int) -> str:
    """n lines, each the line with its number in place of {i}."""
    return "".join(line.format(i=i) + "\n" for i in range(n))


def function(name: str, body: str, params: str = "x") -> str:
    return f"function {name}({params}) {{\n{body}}}\n"


def branchy(ccn: int) -> str:
    """A flat function of cyclomatic complexity ccn: its own path and one more per if."""
    return function("branchy", "  let y = 0;\n" + repeated("  if (x === {i}) y += 1;", ccn - 1) + "  return y;\n")


def cognitive(score: int) -> str:
    """A function of cognitive complexity score: a loop (1), ifs inside it (2 each), at most one if outside it (1)."""
    inside, outside = divmod(score - 1, 2)
    loop = "  for (const v of x) {\n" + repeated("    if (v === {i}) y += 1;", inside) + "  }\n"
    return function("knotty", "  let y = 0;\n" + loop + repeated("  if (y === {i}) y += 1;", outside) + "  return y;\n")


def deep(levels: int) -> str:
    """Ifs nested levels deep."""
    opened = "".join("  " * (i + 1) + f"if (x > {i}) {{\n" for i in range(levels))
    closed = "".join("  " * i + "}\n" for i in range(levels, 0, -1))
    return function("deep", opened + "  " * (levels + 1) + "x += 1;\n" + closed)


def long(code_lines: int, name: str = "long") -> str:
    """A function of code_lines lines, its first and last line included."""
    return function(name, repeated("  x += {i};", code_lines - 2))


def statements(n: int) -> str:
    """n statements on few lines, so the function stays short."""
    return function("busy", "  " + " ".join(f"x += {i};" for i in range(n)) + "\n")


def callbacks(depth: int) -> str:
    """Callbacks nested depth deep."""
    opened = "".join("  " * i + "run(() => {\n" for i in range(depth))
    closed = "".join("  " * i + "});\n" for i in range(depth - 1, -1, -1))
    return opened + closed


def component(code_lines: int, name: str) -> str:
    """A React function component of code_lines lines."""
    rows = repeated("      <p>{{{i}}}</p>", code_lines - 6)
    return f"function {name}() {{\n  return (\n    <div>\n{rows}    </div>\n  );\n}}\n"


def jsx(depth: int) -> str:
    """A component whose JSX nests depth below its root element."""
    elements = depth + 1
    return f"function Nested() {{\n  return {'<div>' * elements}x{'</div>' * elements};\n}}\n"


SCRIPT = {
    "complexity": ("branchy", lambda: branchy(LIMIT["ccn"] + 1), True),
    "sonarjs/cognitive-complexity": ("cognitive", lambda: cognitive(LIMIT["cognitive"] + 1), True),
    "max-depth": ("deep", lambda: deep(LIMIT["nesting"] + 1), True),
    "max-lines-per-function": ("long", lambda: long(LIMIT["nloc"] + 1), True),
    "max-statements": ("statements", lambda: statements(LIMIT["statements"] + 1), True),
    "max-nested-callbacks": ("callbacks", lambda: callbacks(LIMIT["nested_callbacks"] + 1), True),
    "max-lines": ("file", lambda: repeated("x += {i};", LIMIT["file_lines"] + 1), True),
    "no-nested-ternary": ("nested", lambda: "const pick = (a, b) => (a ? 1 : b ? 2 : 3);\n", True),
    "no-else-return": (
        "else",
        lambda: function("sign", "  if (x > 0) {\n    return 1;\n  } else {\n    return -1;\n  }\n"),
        True,
    ),
}


def scripts(suffix: str, params_rule: str) -> list[Plant]:
    """The JavaScript or TypeScript plants: one over each limit, the limit itself and a long flat test green."""
    out = [Plant(f"{name}.{suffix}", make(), rule, red) for rule, (name, make, red) in SCRIPT.items()]
    params = ", ".join(f"p{i}" for i in range(LIMIT["params"] + 1))
    out.append(Plant(f"params.{suffix}", function("many", "  return p0;\n", params), params_rule, True))
    out.append(Plant(f"simple.{suffix}", branchy(LIMIT["ccn"]), "complexity", False))
    flat = long(4 * LIMIT["statements"], "longFlatTest")
    out += [Plant(f"long.test.{suffix}", flat, rule, False) for rule in ("max-lines-per-function", "max-statements")]
    out.append(Plant(f"branchy.test.{suffix}", branchy(LIMIT["ccn"] + 1), "complexity", True))
    return out


def react() -> list[Plant]:
    """The React plants: a component may be 150 lines, not one more; JSX 6 deep; one class component a file."""
    two = "class One extends React.Component {}\nclass Two extends React.Component {}\n"
    flat = long(2 * LIMIT["component_lines"], "LongFlatTest")  # a test file's length wins over a component's
    return [
        Plant("long.test.tsx", flat, "max-lines-per-function", False),
        Plant("Big.tsx", component(LIMIT["component_lines"] + 1, "Big"), "max-lines-per-function", True),
        Plant("Fits.tsx", component(LIMIT["component_lines"], "Fits"), "max-lines-per-function", False),
        Plant("Deep.tsx", jsx(LIMIT["jsx_depth"] + 1), "react/jsx-max-depth", True),
        Plant("Shallow.tsx", jsx(LIMIT["jsx_depth"]), "react/jsx-max-depth", False),
        Plant("Two.tsx", "import React from 'react';\n" + two, "react/no-multi-comp", True),
    ]


def styles() -> list[Plant]:
    """The CSS plants: one over each stylelint limit, and a rule at every limit green."""
    nested = LIMIT["css_nesting"] + 1
    nesting = "".join(f".n{i} {{\n" for i in range(nested + 1)) + "color: red;\n" + "}\n" * (nested + 1)
    compound = " ".join(f".c{i}" for i in range(LIMIT["css_compound"] + 1)) + " { color: red; }\n"
    specific = "".join(f".s{i}" for i in range(LIMIT["css_specificity"] + 1)) + " { color: red; }\n"
    fits = " ".join(f".f{i}" for i in range(LIMIT["css_compound"] - 1)) + " "
    fits += "".join(f".g{i}" for i in range(LIMIT["css_specificity"] - LIMIT["css_compound"] + 1))
    return [
        Plant("nesting.css", nesting, "max-nesting-depth", True),
        Plant("compound.css", compound, "selector-max-compound-selectors", True),
        Plant("specific.css", specific, "selector-max-specificity", True),
        Plant("id.css", "#planted { color: red; }\n", "selector-max-id", True),
        *[
            Plant("fits.css", fits + " { color: red; }\n", rule, False)
            for rule in ("selector-max-compound-selectors", "selector-max-specificity")
        ],
    ]


def plants(kind: str) -> list[Plant]:
    """What is planted for crissp's own configuration (plain JavaScript) or the frontend-lint kit (TypeScript, React)."""
    if kind == "own":
        return scripts("js", "max-params") + styles()
    return scripts("ts", "@typescript-eslint/max-params") + react() + styles()


def verdict(planted: list[Plant], findings: list[dict]) -> list[str]:
    """What is not as planted: a rule that misses a red plant or finds a green one, a plant that does not parse."""
    rules: dict[str, set[str]] = {}
    for f in findings:
        rules.setdefault(f["file"], set()).add(f["rule"])
    wrong = [f"{file} does not parse" for file in sorted(rules) if "parse-error" in rules[file]]
    for p in planted:
        if (p.rule in rules.get(p.file, set())) != p.red:
            how = "must find it, and did not" if p.red else "must not find it, and did"
            wrong.append(f"{p.file}: {p.rule} {how}")
    return wrong


def lint(planted: list[Plant], commands: dict, run, env: dict) -> tuple[list[dict], list[str]]:
    """The planted files, written into a temporary folder and linted there by both tools."""
    findings, problems = [], []
    with tempfile.TemporaryDirectory(prefix="crissp-planted-") as tmp:
        folder = Path(tmp)
        for p in planted:
            (folder / p.file).write_text(p.source, encoding="utf-8")
        for tool, command in commands.items():
            suffixes = frontend_lint.TOOLS[tool][1]
            names = sorted({p.file for p in planted if p.file.endswith(suffixes)})
            found, why = frontend_lint.lint(tool, command, folder, names, run=run, env=env)
            findings += found
            problems += why
    return findings, problems


def kit(env: dict, run, which) -> dict | None:
    """The frontend-lint kit's commands, installed into crissp's cache first; None when it cannot be."""
    npm = which("npm")
    if npm is None:
        print("planted: npm is missing. Install Node.js (brew install node)")
        return None
    where = frontend_lint.place(env)
    return frontend_lint.commands(where) if frontend_lint.install(where, run, npm) else None


def main(argv: list[str], env: dict, run=frontend_lint.call, which=shutil.which) -> int:
    if argv not in (["own"], ["frontend"]):
        print(USAGE)
        return 2
    kind = argv[0]
    commands = own_lint.commands() if kind == "own" else kit(env, run, which)
    if commands is None:
        return 1
    planted = plants(kind)
    findings, problems = lint(planted, commands, run, {**env, "CRISSP_REACT_COMPILER": "0"})
    wrong = problems + verdict(planted, findings)
    for line in wrong:
        print(f"FAILED: {line}")
    what = "crissp's own lint" if kind == "own" else "the frontend-lint kit"
    if not wrong:
        print(f"ok: {what} holds the limits, {len(planted)} planted pieces")
    return 1 if wrong else 0


if __name__ == "__main__":  # pragma: no cover — run by lint.sh; main() is tested
    sys.exit(main(sys.argv[1:], dict(os.environ)))
