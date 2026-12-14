"""What the quality step measures for the Complexity page (E11-F5-01), written into results/quality.json beside the
ratchet's numbers, so the page shows the same scores as the step:

    distribution   [{band, functions}]: every function by its cyclomatic complexity, in Sonar's bands
    candidates     [{file, function, line, end, ccn, cognitive, nloc, nesting, params, over}]: every function over one of
                   crissp's limits (lib/limits.py), the worst first; over names the limits it is over. cognitive and
                   nesting are measured in Python only (lib/cognitive.py, lib/nesting.py), null elsewhere
    sizes          [{file, lines, worst}]: every file's code lines and its worst cyclomatic complexity, the largest first;
                   the test files too (E11-F1-07, D-23), measured for their length only
    held           {limit: its hard value}: the limits the candidates were held to

lizard (the quality step's) gives the cyclomatic complexity, the length and the parameters of every function; a Python
function's cognitive complexity and nesting are matched to it by its name and the lines lizard says it spans.
"""

import math
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cognitive
import nesting

BANDS = ((10, "≤10"), (15, "11–15"), (29, "16–29"), (49, "30–49"), (99, "50–99"), (math.inf, "100+"))
LIMITED = ("ccn", "cognitive", "nloc", "nesting", "params")


def band(ccn: int) -> str:
    return next(label for top, label in BANDS if ccn <= top)


def distribution(functions: dict) -> list[dict]:
    counted = Counter(band(f["ccn"]) for f in functions.values())
    return [{"band": label, "functions": counted[label]} for _, label in BANDS]


def python_scores(root: Path, files) -> dict[str, list[dict]]:
    """Per Python file, every function's short name, first line, cognitive complexity and nesting; a file that does not
    parse has none (the quality step says so as a problem)."""
    found = {}
    for file in (f for f in files if f.endswith(".py")):
        source = (root / file).read_text(errors="replace")
        try:
            deepest = nesting.functions(source)
            found[file] = [
                {"name": f["function"].rsplit(".", 1)[-1], "line": f["line"], "cognitive": f["cognitive"]}
                | {"nesting": deepest[f["line"]]}
                for f in cognitive.functions(source)
            ]
        except SyntaxError:
            found[file] = []
    return found


def _python(entry: dict, python: dict) -> dict:
    """A lizard function's cognitive complexity and nesting: the Python function of its name inside its lines."""
    for f in python.get(entry["file"], []):
        if f["name"] == entry["function"] and entry["line"] <= f["line"] <= entry["end"]:
            return {"cognitive": f["cognitive"], "nesting": f["nesting"]}
    return {"cognitive": None, "nesting": None}


def over(entry: dict, held: dict) -> list[str]:
    """The limits a function is over."""
    return [k for k in LIMITED if entry[k] is not None and entry[k] > held[k].hard]


def _worst_first(entry: dict) -> tuple:
    return -max(entry["ccn"], entry["cognitive"] or 0), entry["file"], entry["function"]


def candidates(functions: dict, python: dict, held: dict) -> list[dict]:
    scored = ({**f, **_python(f, python)} for f in functions.values())
    found = [{**f, "over": over(f, held)} for f in scored]
    return sorted((f for f in found if f["over"]), key=_worst_first)


def sizes(code_lines: dict, functions: dict) -> list[dict]:
    worst: dict[str, int] = {}
    for f in functions.values():
        worst[f["file"]] = max(worst.get(f["file"], 0), f["ccn"])
    found = [{"file": file, "lines": n, "worst": worst.get(file, 0)} for file, n in code_lines.items()]
    return sorted(found, key=lambda f: (-f["lines"], f["file"]))


def report(root: Path, functions: dict, code_lines: dict, held: dict) -> dict:
    """The Complexity page's part of results/quality.json."""
    return {
        "distribution": distribution(functions),
        "candidates": candidates(functions, python_scores(root, {f["file"] for f in functions.values()}), held),
        "sizes": sizes(code_lines, functions),
        "held": {k: held[k].hard for k in LIMITED},
    }
