"""E11-F5-01: what the quality step writes for the Complexity page (lib/quality_map.py, lib/nesting.py): the
distribution of every function's complexity in Sonar's bands, the candidates over any of crissp's limits with all their
scores (cyclomatic, cognitive, length, nesting, parameters), and every file's code lines with its worst score."""

import sys
import textwrap
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import limits
import nesting
import quality_map

DEEP = """
def deep(a):
    if a:
        for x in a:
            while x:
                with open(x) as f:
                    try:
                        if f and a or x:
                            return 1
                    except OSError:
                        return 2
    return 0
"""


def lizard(file, function, ccn, **at):
    """One function as quality.complexity() gives it: by default on lines 1 to 5, five lines long, one parameter."""
    found = {"file": file, "function": function, "line": 1, "end": 5, "ccn": ccn, "nloc": 5, "params": 1}
    return {f"{file}::{function}": found | at}


def test_nesting_counts_blocks_the_way_pylint_does_elif_on_its_level_inner_functions_apart():
    source = textwrap.dedent(
        """
        def flat(a):
            return a

        def ladder(a):
            if a == 1:
                return 1
            elif a == 2:
                return 2
            elif a == 3:
                if a:
                    return 3
            else:
                return 4

        class Shop:
            def price(self, a):
                def inner(b):
                    if b:
                        if b:
                            return 1
                return inner(a)
        """
    )
    found = nesting.functions(source)
    assert found == {2: 0, 5: 2, 17: 0, 18: 2}  # by the line each starts on
    assert nesting.functions(DEEP) == {2: 6}
    assert nesting.functions("x = (lambda a: a if a else 0)\n") == {}


def test_the_bands_are_sonars_and_every_function_counts_once():
    functions = {}
    for n, ccn in enumerate([1, 10, 11, 15, 16, 29, 30, 49, 50, 99, 100, 300]):
        functions |= lizard("a.py", f"f{n}", ccn)
    assert [quality_map.band(c) for c in (10, 11, 16, 30, 50, 100)] == [
        "≤10",
        "11–15",
        "16–29",
        "30–49",
        "50–99",
        "100+",
    ]
    assert quality_map.distribution(functions) == [
        {"band": "≤10", "functions": 2},
        {"band": "11–15", "functions": 2},
        {"band": "16–29", "functions": 2},
        {"band": "30–49", "functions": 2},
        {"band": "50–99", "functions": 2},
        {"band": "100+", "functions": 2},
    ]


def test_candidates_are_over_any_limit_with_every_score_the_worst_first(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app/shop.py").write_text(
        DEEP.lstrip("\n") + "\n\nclass Cart:\n    def add(self, a):\n        return a\n"
    )
    (tmp_path / "app/bad.py").write_text("def (:\n")
    (tmp_path / "app/empty.py").write_text("")
    functions = {
        **lizard("app/shop.py", "deep", 9, line=1, end=11, nloc=11),  # nesting 6: over 4
        **lizard("app/shop.py", "add", 3, line=14, end=15, params=7),  # Cart.add in ast, add in lizard: 7 params
        **lizard("app/cart.js", "render", 40, line=3, end=90, nloc=80),  # no cognitive and no nesting outside Python
        **lizard("app/cart.js", "small", 2),
        **lizard("app/bad.py", "broken", 16),  # not Python after all: its own scores stay unknown
    }
    sizes = {"app/shop.py": 15, "app/cart.js": 100, "app/bad.py": 1, "app/empty.py": 0}
    found = quality_map.report(tmp_path, functions, sizes, limits.CRISSP)
    rows = [(c["file"], c["function"], c["ccn"], c["cognitive"], c["nesting"], c["over"]) for c in found["candidates"]]
    assert rows == [
        ("app/cart.js", "render", 40, None, None, ["ccn", "nloc"]),
        ("app/bad.py", "broken", 16, None, None, ["ccn"]),
        ("app/shop.py", "deep", 9, 16, 6, ["cognitive", "nesting"]),
        ("app/shop.py", "add", 3, 0, 0, ["params"]),
    ]
    assert found["candidates"][0] | {"over": []} == {
        "file": "app/cart.js",
        "function": "render",
        "line": 3,
        "end": 90,
        "ccn": 40,
        "nloc": 80,
        "params": 1,
        "cognitive": None,
        "nesting": None,
        "over": [],
    }
    assert found["sizes"] == [
        {"file": "app/cart.js", "lines": 100, "worst": 40},
        {"file": "app/shop.py", "lines": 15, "worst": 9},
        {"file": "app/bad.py", "lines": 1, "worst": 16},
        {"file": "app/empty.py", "lines": 0, "worst": 0},
    ]
    assert found["held"] == {"ccn": 15, "cognitive": 15, "nloc": 60, "nesting": 4, "params": 6}
    assert [b["functions"] for b in found["distribution"]] == [3, 0, 1, 1, 0, 0]
