"""crissp/testsuite/lib/touch.py (E11-F2-01): the commit hook judges each changed function, staged against HEAD. A new
function meets the limits; a clean one stays clean; one that was already over them leaves simpler; an untouched one is
the ratchet's. Lizard is stood in (never a real run in a test); cognitive complexity is the real lib/cognitive.py."""

import ast
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from lizard_kit import planted

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
spec = importlib.util.spec_from_file_location("touch_under_test", LIB / "touch.py")
touch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(touch)

BRANCHES = (ast.If, ast.For, ast.While, ast.BoolOp, ast.IfExp)


def _rows(text: str) -> list[dict]:
    """A small lizard for Python: complexity 1 + the branches, length its lines, its parameters; names as lizard gives
    them (a method by its own name, a nested function as outer.inner)."""
    found = []

    def walk(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef):
                name = prefix + child.name
                ccn = 1 + sum(isinstance(n, BRANCHES) for n in ast.walk(child))
                nloc = child.end_lineno - child.lineno + 1
                found.append(
                    {
                        "name": name,
                        "line": child.lineno,
                        "end": child.end_lineno,
                        "ccn": ccn,
                        "nloc": nloc,
                        "params": len(child.args.args),
                    }
                )
                walk(child, name + ".")
            else:
                walk(child, prefix)

    walk(ast.parse(text), "")
    return found


def _python_lizard(files: dict[str, str]) -> dict[str, list[dict]]:
    return {path: _rows(text) for path, text in files.items()}


lizard = planted(_python_lizard)


def branchy(name: str, branches: int, extra: str = "") -> str:
    body = "".join(f"    if a == {n}:\n        a += {n}\n" for n in range(branches))
    return f"def {name}(a):\n{body}{extra}    return a\n"


def nested(name: str, depth: int) -> str:
    lines = [f"def {name}(a):"] + [f"{'    ' * (n + 1)}if a > {n}:" for n in range(depth)]
    return "\n".join(lines) + f"\n{'    ' * (depth + 1)}return 1\n    return 0\n"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "crissp/testsuite").mkdir(parents=True)
    (tmp_path / "crissp/testsuite/suites.json").write_text(json.dumps({"audit": {"quality": {"paths": ["app"]}}}))
    return tmp_path


def judge(repo, changes, **kw):
    encoded = [(rel, None if a is None else a.encode(), None if b is None else b.encode()) for rel, a, b in changes]
    return touch.check(repo, encoded, lizard=kw.pop("lizard", lizard), **kw)


def test_a_new_function_within_the_limits_passes_and_one_over_them_is_refused(repo):
    assert judge(repo, [("app/shop.py", None, branchy("price", 3))]) == []
    said = judge(repo, [("app/shop.py", None, branchy("price", 3) + "\n\n" + branchy("knot", 15))])
    assert said[0] == "app/shop.py::knot is new and over the limit: cyclomatic complexity 16 (limit 15)."
    assert "Raising a limit or a disable comment is refused" in said[-1] and "take one job out" in said[-1]


def test_a_clean_function_that_is_changed_must_stay_clean(repo):
    assert judge(repo, [("app/shop.py", branchy("price", 3), branchy("price", 5))]) == []
    said = judge(repo, [("app/shop.py", branchy("price", 3), branchy("price", 15))])
    assert said[0] == ("app/shop.py::price was within the limits and now is not: cyclomatic complexity 16 (limit 15).")


def test_a_legacy_function_that_is_touched_must_leave_simpler(repo):
    before = branchy("knot", 19)  # 20, over the limit already
    assert judge(repo, [("app/shop.py", before, branchy("knot", 17))]) == []  # simpler: passes
    same = branchy("knot", 19, extra="    a = a * 2\n")  # touched, not simpler, and longer
    said = judge(repo, [("app/shop.py", before, same)])
    assert said[0].startswith("app/shop.py::knot was changed and is still cyclomatic complexity 20 (limit 15)")
    assert "Touched it, so leave it simpler" in said[0]
    swapped = branchy("knot", 19).replace("a += 3", "a -= 3")  # touched, the same scores: not simpler
    assert "Touched it, so leave it simpler" in judge(repo, [("app/shop.py", before, swapped)])[0]


def test_an_untouched_legacy_function_is_the_ratchets_not_the_hooks(repo):
    before = branchy("knot", 19) + "\n\n" + branchy("price", 2)
    after = branchy("knot", 19) + "\n\n" + branchy("price", 4)
    assert judge(repo, [("app/shop.py", before, after)]) == []


def test_a_renamed_function_counts_as_new(repo):
    said = judge(repo, [("app/shop.py", branchy("knot", 19), branchy("knot_two", 19))])
    assert said[0].startswith("app/shop.py::knot_two is new and over the limit")


def test_on_touch_strict_wants_a_touched_legacy_function_within_the_limits(repo):
    (repo / "crissp/testsuite/suites.json").write_text(
        json.dumps({"audit": {"quality": {"paths": ["app"]}}, "complexity": {"on_touch": "strict"}})
    )
    said = judge(repo, [("app/shop.py", branchy("knot", 19), branchy("knot", 17))])
    assert said[0] == (
        "app/shop.py::knot was changed and is still cyclomatic complexity 18 (limit 15), cognitive complexity 17 "
        "(limit 15); on_touch is strict: a touched function must be within the limits."
    )


def test_cognitive_complexity_counts_for_python(repo):
    said = judge(repo, [("app/shop.py", None, nested("deep", 6))])  # 1+2+3+4+5+6 = 21
    assert said[0] == "app/shop.py::deep is new and over the limit: cognitive complexity 21 (limit 15)."


def test_other_languages_are_judged_by_lizard_alone(repo):
    def js(files):
        return {
            p: [
                {"name": "render", "line": 1, "end": 70, "ccn": 3, "nloc": 70, "params": 1},
                {"name": "(anonymous)", "line": 2, "end": 2, "ccn": 1, "nloc": 1, "params": 0},
            ]
            for p in files
        }

    said = judge(repo, [("app/ui.js", None, "function render(a) {}\n")], lizard=planted(js))
    assert said[0] == "app/ui.js::render is new and over the limit: lines 70 (limit 60)."


def test_a_split_that_only_games_the_counter_is_refused(repo):  # E11-F2-04
    split = "def part1(a):\n    return a\n\n\ndef checkout(a):\n    return pay(a)\n\n\ndef pay(a):\n    return a\n"
    said = judge(repo, [("app/shop.py", None, split)])
    assert said[:2] == [
        "app/shop.py::part1 is new and its name says nothing: name it for what it does or gives back.",
        "app/shop.py::checkout only hands its arguments on to pay: fold it into pay or give it a job of its own.",
    ]
    old = "def pay(a):\n    return a\n"
    seam = "def checkout(a):\n    return pay(a)\n\n\n" + old  # pay was there before: a seam, not a game
    assert judge(repo, [("app/shop.py", old, seam)]) == []
    named = "def part1(a):\n    return a\n"
    assert judge(repo, [("app/shop.py", named, named + "\n# more\n")]) == []  # not new: not judged by its name


def test_a_projects_stricter_limit_holds(repo):
    (repo / "crissp/testsuite/suites.json").write_text(
        json.dumps({"audit": {"quality": {"paths": ["app"]}}, "complexity": {"limits": {"ccn": 5}}})
    )
    assert "cyclomatic complexity 7 (limit 5)" in judge(repo, [("app/shop.py", None, branchy("price", 6))])[0]


def test_only_the_products_code_is_judged(repo):
    knot = branchy("knot", 19)
    assert (
        judge(
            repo,
            [
                ("app/tests/test_shop.py", None, knot),  # a test
                ("app/README.md", None, knot),  # no code
                ("tools/script.py", None, knot),  # outside audit.quality.paths
                ("app/gone.py", knot, None),  # removed
                ("app/same.py", knot, knot),  # not changed
            ],
        )
        == []
    )


def test_what_cannot_be_measured_stops_the_commit_never_passes_it(repo):
    def broken(files):
        raise touch.quality.QualityError("lizard could not run (exit 127): uv: not found")

    said = judge(repo, [("app/shop.py", None, branchy("price", 1))], lizard=broken)
    assert said == [
        "the changed functions could not be measured: lizard could not run (exit 127): uv: not found",
        touch.ADVICE,
    ]
    assert judge(repo, [("app/shop.py", None, "def f(:\n")], lizard=planted(lambda files: {p: [] for p in files})) == []


def test_a_lizard_that_misses_the_planted_knots_stops_the_commit(repo):  # E11-F3-02
    said = judge(
        repo, [("app/shop.py", None, branchy("price", 1))], lizard=lambda files: {p: [] for p in files}
    )  # sees nothing
    assert said[0].startswith("the changed functions could not be measured: canary not caught: a planted Python")


def test_lizard_measures_both_versions_in_one_run(monkeypatch):
    asked = []

    def runner(argv, cwd):
        asked.append(argv)
        paths = [a for a in argv if a.endswith(".py")]
        rows = [f'3,4,20,2,5,"f@1-5@{p}","{p}","f","f( a , b )",1,5' for p in paths]
        return 0, "\n".join(rows) + "\n", ""

    monkeypatch.setattr(touch.quality, "runner", runner)
    found = touch.run_lizard({"old/app/a.py": "def f(a, b):\n    pass\n", "new/app/a.py": "x = 1\n"})
    assert len(asked) == 1 and asked[0][:6] == ["uv", "tool", "run", "--quiet", "--from", touch.quality.LIZARD]
    assert found["old/app/a.py"] == [{"name": "f", "line": 1, "end": 5, "ccn": 4, "nloc": 3, "params": 2}]
    monkeypatch.setattr(touch.quality, "runner", lambda argv, cwd: (2, "", "no uv"))
    with pytest.raises(touch.quality.QualityError, match="no uv"):
        touch.run_lizard({"new/app/a.py": "x = 1\n"})


def test_the_same_name_twice_in_a_file_is_told_apart_by_its_place(repo):
    two = "def outer(a):\n    def f(b):\n        return b\n    return f(a)\n\n\ndef f(c):\n    return c\n"
    keyed = touch.keyed([{"name": "f", "line": 2}, {"name": "outer", "line": 1}, {"name": "f", "line": 7}])
    assert list(keyed) == ["outer", "f", "f#2"]  # in the order of the file
    assert judge(repo, [("app/two.py", None, two)]) == []
