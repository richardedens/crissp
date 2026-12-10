"""crissp/testsuite/lib/cognitive.py (E11-F1-05, D-05): cognitive complexity of Python functions, the way Sonar defines
it (a break in the linear flow counts 1, plus 1 for each level it is nested in), on the standard library's ast."""

import importlib.util
import json
import runpy
import sys
import textwrap
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
spec = importlib.util.spec_from_file_location("cognitive_under_test", LIB / "cognitive.py")
cognitive = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cognitive)


def scores(source: str) -> dict[str, int]:
    return {f["function"]: f["cognitive"] for f in cognitive.functions(textwrap.dedent(source))}


@pytest.mark.parametrize(
    "source, expected",
    [
        ("def f(a):\n    return a + 1\n", 0),  # straight code
        ("def f(a, b):\n    if a:\n        return 1\n    elif b:\n        return 2\n    else:\n        return 3\n", 3),
        (  # Sonar's sum_of_primes without the labelled continue: 1 + 2 + 3
            """
            def f(top):
                total = 0
                for i in range(1, top + 1):
                    for j in range(2, i):
                        if i % j == 0:
                            continue
                    total += i
                return total
            """,
            6,
        ),
        ("def f(a, b, c, d):\n    if a and b and c or d:\n        return 1\n", 3),  # if, the and-run, the or
        ("def f(a, b):\n    return a and b\n", 1),
        (  # a loop, and the except inside it nested once: 1 + 2
            """
            def f(items):
                for x in items:
                    try:
                        x.go()
                    except ValueError:
                        pass
                    finally:
                        x.close()
            """,
            3,
        ),
        ("def f(a):\n    return 1 if a else 2\n", 1),
        ("def f(a, b):\n    if a:\n        return 1 if b else 2\n", 3),  # the ternary nested in the if: 1 + 2
        ("def f(n):\n    return f(n - 1) if n else 0\n", 2),  # recursion counts 1
        (  # a match counts once, its cases do not; what is inside a case is nested
            """
            def f(cmd):
                match cmd:
                    case "a":
                        if cmd:
                            return 1
                    case _:
                        return 0
            """,
            3,
        ),
        ("def f(a):\n    while a:\n        a -= 1\n    else:\n        a = 0\n", 1),  # a loop's else: no break in flow
        (
            "def f(a, b):\n    if a:\n        pass\n    else:\n        if b:\n            pass\n",
            4,
        ),  # else, then if nested
        ("def f(xs):\n    return sorted(xs, key=lambda x: 1 if x else 0)\n", 2),  # a lambda nests what is in it
        ("def f(a):\n    with a:\n        if a:\n            pass\n", 1),  # with is no break in flow
    ],
)
def test_each_break_in_the_flow_counts_one_plus_its_nesting(source, expected):
    assert scores(source)["f"] == expected


def test_every_function_is_scored_on_its_own_with_its_place():
    found = cognitive.functions(
        textwrap.dedent(
            """
            class Shop:
                def price(self, a):
                    def inner(b):
                        if b:
                            return 1
                        return 0
                    return inner(a)

            async def fetch(a):
                if a:
                    return 1
            """
        )
    )
    assert found == [
        {"function": "Shop.price", "line": 3, "end": 8, "cognitive": 0},
        {"function": "Shop.price.inner", "line": 4, "end": 7, "cognitive": 1},
        {"function": "fetch", "line": 10, "end": 12, "cognitive": 1},
    ]


def test_code_lines_leave_out_blank_lines_and_comments():
    assert cognitive.code_lines("# a comment\n\nx = 1\n   \n  # another\ny = 2  # trailing\n") == 2


def test_the_command_line_scores_files_as_json(tmp_path, capsys):
    (tmp_path / "a.py").write_text("def f(a):\n    if a:\n        return 1\n")
    (tmp_path / "broken.py").write_text("def f(:\n")
    assert cognitive.main(["cognitive.py", str(tmp_path / "a.py"), str(tmp_path / "broken.py")]) == 0
    said = json.loads(capsys.readouterr().out)
    assert said[0] == {
        "file": str(tmp_path / "a.py"),
        "code_lines": 3,
        "functions": [{"function": "f", "line": 1, "end": 3, "cognitive": 1}],
    }
    assert said[1]["file"].endswith("broken.py") and said[1]["error"].startswith("not Python")
    assert cognitive.main(["cognitive.py"]) == 2


def test_run_as_a_script_it_exits_with_mains_answer(tmp_path, monkeypatch, capsys):
    (tmp_path / "a.py").write_text("x = 1\n")
    monkeypatch.setattr(sys, "argv", ["cognitive.py", str(tmp_path / "a.py")])
    with pytest.raises(SystemExit) as done:
        runpy.run_path(str(LIB / "cognitive.py"), run_name="__main__")
    assert done.value.code == 0
