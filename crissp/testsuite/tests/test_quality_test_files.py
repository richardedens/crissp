"""E11-F1-07 (D-23): test files are held to the 400-line file limit too. crissp/testsuite/lib/quality.py measures them
for long_files only (complexity and duplication keep leaving them out), takes in today's over-limit ones on the first
run as they are, and from then on they only shrink; vendored code is never measured. Fixture projects in tmp_path,
with git (the selection is `git ls-files`); lizard is stood in: never a real run in a test."""

import copy
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import baseline_moves
import complexity_page

spec = importlib.util.spec_from_file_location("quality_test_files_under_test", LIB / "quality.py")
quality = importlib.util.module_from_spec(spec)
spec.loader.exec_module(quality)

NOW = quality.baseline_limits.hard_of(quality.limits.CRISSP)  # the limits a baseline of today records
BASELINE = "crissp/testsuite/quality-baseline.json"
CLEAN = "crissp/testsuite/clean-paths.json"
PRODUCT = {"paths": ["app"]}
CRISSP = {  # crissp's own quality section (suites.json), copied: never the real repository
    "paths": ["src", "crissp", "site"],
    "exclude": ["*/package_tests/*", "*/sast/tests/*", "*/uxsuite/tests/*", "*/deploy/tests/*"],
}
KNOT = (  # cognitive complexity 16: five nested ifs and one boolean run
    "def knot(a):\n    if a:\n        if a:\n            if a:\n                if a:\n"
    "                    if a and a:\n                        return 1\n"
)
BLOCK = "def copied(values):\n" + "".join(f"    total = total + values[{n}] * {n + 1}\n" for n in range(12))


class Lizard:
    """Stands in for the pinned lizard: every file it is asked about has one function of the complexity it was given
    (the planted knots always 30, so they are caught), and it records the files it was asked about."""

    def __init__(self, ccn=30):
        self.ccn, self.asked = ccn, []

    def __call__(self, argv, cwd):
        asked = argv[argv.index("--csv") + 1 :]
        self.asked += asked
        rows = [self._row(f, 30 if f.startswith("crissp-canary/") else self.ccn) for f in asked]
        return 0, "\n".join(rows) + "\n", ""

    @staticmethod
    def _row(file, ccn):
        return f'5,{ccn},40,1,6,"knot@1-6@{file}","{file}","knot","knot( x )",1,6'


def code_lines(n: int) -> str:
    """n lines that each count as a code line."""
    return "".join(f"x{i} = {i}\n" for i in range(n))


def write(root: Path, rel: str, text: str) -> None:
    """Write a file of the fixture project and track it (forced: vendored folders are often ignored)."""
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text)
    subprocess.run(["git", "add", "-f", "--", rel], cwd=root, check=True)


def project(root: Path, conf: dict) -> Path:
    """A fixture project: a git repository with the quality section given."""
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / "crissp/testsuite").mkdir(parents=True)
    (root / "crissp/testsuite/suites.json").write_text(json.dumps({"steps": [], "audit": {"quality": conf}}))
    return root


@pytest.fixture
def shop(tmp_path):
    """A product brought in with crissp init: app/, with one small backend file."""
    root = project(tmp_path, PRODUCT)
    write(root, "app/backend/shop.py", "def price(values):\n    return values\n")
    return root


RUNNER = quality.runner  # put back after every run


def measure(root: Path, capsys, lizard=None) -> tuple[int, str]:
    """One run of the quality step: its exit code and what it said."""
    quality.runner = lizard or Lizard()
    try:
        code = quality.main(["quality.py"], root)
    finally:
        quality.runner = RUNNER
    return code, capsys.readouterr().out


def baseline(root: Path) -> dict:
    return json.loads((root / BASELINE).read_text())


def held_at(data: dict, file: str) -> list[float]:
    """Every number the baseline holds for this file (wherever the ratchet keeps it)."""
    return [v for path, v in baseline_moves.numbers(data).items() if path.endswith("/" + file)]


def regressions(said: str) -> list[str]:
    return [line for line in said.splitlines() if line.startswith("REGRESSION")]


# test_files(found, conf): the pure selection


def test_test_files_picks_the_test_files_by_todays_test_globs():
    """covers: E11-F1-07/AC-1 — test_files(found, conf) picks every test file by today's test globs, and only those.

    A file that is no code (a README, a JSON fixture) under a tests folder is no test file: it is never measured."""
    tests = [
        "app/backend/tests/test_shop.py",
        "app/backend/tests/conftest.py",
        "app/backend/test/helpers.py",
        "app/frontend/src/__tests__/cart.js",
        "app/backend/test_orders.py",
        "app/backend/orders_test.py",
        "app/go/cart_test.go",
        "app/frontend/src/cart.test.ts",
        "app/frontend/src/cart.spec.js",
    ]
    others = ["app/backend/shop.py", "app/frontend/src/cart.ts", "app/backend/tests/README.md", "app/tests/data.json"]
    assert sorted(quality.test_files([*others, *tests], PRODUCT)) == sorted(tests)


def test_test_files_never_picks_vendored_code():
    """covers: E11-F1-07/AC-5 — test_files leaves out every test file under node_modules, dist or build."""
    vendored = [
        "app/frontend/node_modules/pkg/test/index.js",
        "app/frontend/node_modules/pkg/tests/test_pkg.py",
        "app/frontend/node_modules/pkg/a.test.js",
        "app/dist/tests/test_a.py",
        "app/build/tests/test_b.py",
        "app/frontend/build/cart.spec.js",
    ]
    assert quality.test_files([*vendored, "app/frontend/src/a.test.js"], PRODUCT) == ["app/frontend/src/a.test.js"]


# AC-1, AC-2: the ratchet over test files


@pytest.mark.parametrize("test_file", ["app/backend/tests/test_big.py", "app/frontend/src/cart.test.js"])
def test_a_new_test_file_over_the_limit_is_red_and_named_too_long(shop, capsys, test_file):
    """covers: E11-F1-07/AC-1 — after the first run, a new test file of 401 code lines makes the quality step red,
    naming the file and "too long"; one of 400 is within the limit."""
    write(shop, "app/backend/tests/test_shop.py", code_lines(400))
    assert measure(shop, capsys)[0] == 0
    assert held_at(baseline(shop), "app/backend/tests/test_shop.py") == []  # 400 is within the limit
    write(shop, test_file, code_lines(401))
    code, said = measure(shop, capsys)
    assert code == 1
    assert any(test_file in line and "too long" in line for line in regressions(said)), said
    assert held_at(baseline(shop), test_file) == []  # a red run never moves the baseline


def test_a_held_test_file_that_grows_is_red_and_one_that_shrinks_lowers_its_baseline(shop, capsys):
    """covers: E11-F1-07/AC-2 — a test file in the baseline that grows by one line is red with "grew longer"; one
    that shrinks lowers its baseline, and growing back past the lowered number is red again."""
    held = "app/backend/tests/test_shop.py"
    write(shop, held, code_lines(450))
    assert measure(shop, capsys)[0] == 0
    assert held_at(baseline(shop), held) == [450]

    write(shop, held, code_lines(451))
    code, said = measure(shop, capsys)
    assert code == 1
    assert any(held in line and "grew longer" in line for line in regressions(said)), said
    assert held_at(baseline(shop), held) == [450]

    write(shop, held, code_lines(449))
    assert measure(shop, capsys)[0] == 0
    assert held_at(baseline(shop), held) == [449]

    write(shop, held, code_lines(450))
    code, said = measure(shop, capsys)
    assert code == 1 and any(held in line and "grew longer" in line for line in regressions(said)), said


# AC-3: the first run takes them in, as they are


LAYOUTS = {  # name: (the quality section, a code file, a test file over the limit, the clean parts before)
    "product": (PRODUCT, "app/backend/shop.py", "app/backend/tests/test_shop.py", ["app"]),
    "crissp": (CRISSP, "crissp/testsuite/lib/shop.py", "crissp/testsuite/tests/test_shop.py", ["crissp"]),
}


def before_upgrade(root: Path, clean: list[str]) -> tuple[dict, dict]:
    """What the quality step of today left: a baseline without test files, and the clean parts (tests unmeasured)."""
    held = {"complex": {}, "cognitive": {}, "long_files": {}, "duplicated_lines": 0, "limits": NOW}
    parts = {"clean": clean, "limits": NOW}
    (root / BASELINE).write_text(json.dumps(held, indent=1) + "\n")
    (root / CLEAN).write_text(json.dumps(parts, indent=1) + "\n")
    return held, parts


def laid_out(root: Path, layout: str) -> str:
    """The fixture project in this layout, with a small code file and a test file of 450 code lines; the test file."""
    conf, code, test, _ = LAYOUTS[layout]
    project(root, conf)
    write(root, code, "def price(values):\n    return values\n")
    write(root, test, code_lines(450))
    return test


@pytest.mark.parametrize("layout", sorted(LAYOUTS))
@pytest.mark.parametrize("upgraded", [True, False], ids=["upgraded", "brought-in"])
def test_the_first_run_takes_in_todays_long_test_files_as_they_are(tmp_path, capsys, layout, upgraded):
    """covers: E11-F1-07/AC-3 — the first run after the upgrade (a baseline and clean parts from before), or the first
    run of a project just brought in (none), takes in the long test files as they are: green, and recorded; the next
    run holds them, and one more line is red."""
    test = laid_out(tmp_path, layout)
    if upgraded:
        before_upgrade(tmp_path, LAYOUTS[layout][3])
    lizard = Lizard(ccn=1)
    code, said = measure(tmp_path, capsys, lizard)
    assert code == 0, said
    assert held_at(baseline(tmp_path), test) == [450]
    assert measure(tmp_path, capsys, Lizard(ccn=1))[0] == 0  # held: nothing new

    write(tmp_path, test, code_lines(451))
    code, said = measure(tmp_path, capsys, Lizard(ccn=1))
    assert code == 1
    assert any(test in line and "grew longer" in line for line in regressions(said)), said


def test_the_take_in_passes_the_commit_guard_of_a_product_once_only(tmp_path, capsys):
    """covers: E11-F1-07/AC-3 — in a product, the baselines the first run wrote pass the commit guard's judgement of how
    a baseline may move (lib/baseline_moves.py, lib/gatekeep.py), so nothing is red at once; a long test file added by
    hand to the baseline afterwards is a loosened gate."""
    test = laid_out(tmp_path, "product")
    held, parts = before_upgrade(tmp_path, LAYOUTS["product"][3])
    assert measure(tmp_path, capsys, Lizard(ccn=1))[0] == 0
    after = baseline(tmp_path)
    assert held_at(after, test) == [450]
    assert baseline_moves.quality(held, after)
    parts_after = json.loads((tmp_path / CLEAN).read_text())
    assert parts_after == parts or baseline_moves.clean(parts, parts_after)

    sneaked = copy.deepcopy(after)
    for entries in _holding(sneaked, test):
        entries["app/backend/tests/test_other.py"] = 450
    assert not baseline_moves.quality(after, sneaked)


def _holding(data, file: str) -> list[dict]:
    """The dicts in a baseline that hold this file as a key."""
    if not isinstance(data, dict):
        return []
    here = [data] if file in data else []
    return here + [d for value in data.values() for d in _holding(value, file)]


# AC-4, AC-5: what stays out


def test_complexity_and_duplication_still_leave_test_files_out(shop, capsys):
    """covers: E11-F1-07/AC-4 — a test file that is long, complex and duplicated is measured for its length only: no
    complexity, no cognitive complexity and no duplication finding names it."""
    test = "app/backend/tests/test_knotted.py"
    write(shop, "app/backend/copy.py", BLOCK)
    write(shop, test, code_lines(420) + KNOT + BLOCK + "\n\n" + BLOCK.replace("copied", "again"))
    lizard = Lizard()
    assert measure(shop, capsys, lizard)[0] == 0
    report = json.loads((shop / "crissp/testsuite/results/quality.json").read_text())
    assert test in [f["file"] for f in report["long_files"]]  # measured for its length (D-23)
    assert test not in lizard.asked
    assert all(c["file"] != test for c in [*report["complex"], *report["cognitive"], *report["candidates"]])
    assert report["duplication"]["lines"] == 0
    assert all(f != test for block in report["duplication"]["blocks"] for f, _ in block["at"])


VENDORED = [
    "app/frontend/node_modules/pkg/index.js",
    "app/frontend/node_modules/pkg/tests/test_pkg.py",
    "app/frontend/node_modules/pkg/pkg.test.js",
    "app/dist/bundle.js",
    "app/dist/tests/test_bundle.py",
    "app/build/lib/shop.py",
    "app/build/tests/test_shop.py",
]


def test_vendored_code_is_never_measured(shop, capsys):
    """covers: E11-F1-07/AC-5 — long code and long test files under node_modules, dist or build, tracked or not, are
    never measured: not for length, not for complexity, not on the page's files."""
    for rel in VENDORED:
        write(shop, rel, code_lines(450))
    lizard = Lizard()
    assert measure(shop, capsys, lizard)[0] == 0
    report = json.loads((shop / "crissp/testsuite/results/quality.json").read_text())
    named = {f["file"] for f in [*report["long_files"], *report["sizes"]]} | set(lizard.asked)
    assert named.isdisjoint(VENDORED)
    assert held_at(baseline(shop), "app/dist/bundle.js") == []


# AC-6: the Complexity page


def _listing(state: dict, file: str) -> dict[str, list[dict]]:
    """The page's lists that name this file: list name → its entries for it."""
    found = {}
    for key, value in state.items():
        if isinstance(value, list):
            entries = [e for e in value if isinstance(e, dict) and e.get("file") == file]
            found.update({key: entries} if entries else {})
    return found


def test_the_complexity_page_lists_a_long_test_file_like_any_long_file(shop, capsys):
    """covers: E11-F1-07/AC-6 — the Complexity page's data (lib/complexity_page.py) lists a long test file wherever it
    lists a long code file of the same length, with its code lines."""
    write(shop, "app/backend/big.py", code_lines(450))
    write(shop, "app/backend/tests/test_big.py", code_lines(450))
    assert measure(shop, capsys, Lizard(ccn=1))[0] == 0
    state = complexity_page.state(shop)
    code, test = _listing(state, "app/backend/big.py"), _listing(state, "app/backend/tests/test_big.py")
    assert code, "the long code file is on the page"
    assert sorted(test) == sorted(code)
    assert all(e["lines"] == 450 for entries in test.values() for e in entries if "lines" in e)


# D-24: suites.json's exclude keeps code out, never a test file

EXCLUDING = {"paths": ["crissp"], "exclude": ["*/uxsuite/tests/*", "*/generated/*"]}


def test_a_test_file_under_an_excluded_glob_still_counts_and_is_taken_in(tmp_path, capsys):
    """covers: E11-F1-07/AC-3 — (D-24) a test file under a glob of suites.json's exclude is picked by the test globs
    alone: the first run takes it in as it is, and one more line is red."""
    test = "crissp/uxsuite/tests/test_page.py"
    project(tmp_path, EXCLUDING)
    write(tmp_path, "crissp/uxsuite/page.py", "def page(values):\n    return values\n")
    write(tmp_path, test, code_lines(450))
    assert quality.test_files([test, "crissp/uxsuite/page.py"], EXCLUDING) == [test]
    code, said = measure(tmp_path, capsys, Lizard(ccn=1))
    assert code == 0, said
    assert held_at(baseline(tmp_path), test) == [450]

    write(tmp_path, test, code_lines(451))
    code, said = measure(tmp_path, capsys, Lizard(ccn=1))
    assert code == 1
    assert any(test in line and "grew longer" in line for line in regressions(said)), said


def test_a_code_file_under_an_excluded_glob_is_still_left_out(tmp_path, capsys):
    """covers: E11-F1-07/AC-5 — (D-24) suites.json's exclude still keeps a code file out, as today: a long and complex
    code file under it is never measured."""
    excluded = "crissp/generated/big.py"
    project(tmp_path, EXCLUDING)
    write(tmp_path, "crissp/uxsuite/page.py", "def page(values):\n    return values\n")
    write(tmp_path, excluded, code_lines(450) + KNOT)
    lizard = Lizard()
    assert measure(tmp_path, capsys, lizard)[0] == 0
    report = json.loads((tmp_path / "crissp/testsuite/results/quality.json").read_text())
    named = {f["file"] for f in [*report["long_files"], *report["sizes"], *report["cognitive"]]} | set(lizard.asked)
    assert excluded not in named
    assert held_at(baseline(tmp_path), excluded) == []


# Once: a baseline that holds the test files already takes in no new long test file at another stricter limit

RECORDED = NOW | {"test_file_lines": 400}  # the record of a baseline that holds the test files (E11-F1-07)
LOOSER = RECORDED | {"ccn": 15}  # the same record, from before crissp's complexity limit came down


def test_a_take_in_at_a_stricter_limit_never_takes_in_a_new_long_test_file(shop, capsys):
    """covers: E11-F1-07/AC-1 — once the baseline holds the test files, a take-in at another stricter limit still
    finds a new test file over 400 too long: red, never taken in."""
    held = {"complex": {}, "cognitive": {}, "long_files": {}, "duplicated_lines": 0, "limits": LOOSER}
    (shop / BASELINE).write_text(json.dumps(held, indent=1) + "\n")
    write(shop, "app/backend/tests/test_new.py", code_lines(450))
    code, said = measure(shop, capsys, Lizard(ccn=12))
    assert code == 1
    assert any("app/backend/tests/test_new.py" in line and "too long" in line for line in regressions(said)), said
    assert baseline(shop) == held  # a red run never moves the baseline


def test_the_guard_refuses_a_long_test_file_taken_in_at_another_stricter_limit():
    """covers: E11-F1-07/AC-1 — the commit guard's judgement (lib/baseline_moves.py): once the record names the test
    files, a take-in at another stricter limit may take in what was within that limit, never a new long test file."""
    before = {"complex": {}, "cognitive": {}, "long_files": {}, "duplicated_lines": 0, "limits": LOOSER}
    taken = {**before, "complex": {"app/backend/shop.py::price": 12}, "limits": RECORDED}
    assert baseline_moves.quality(before, taken)
    sneaked = {**taken, "long_files": {"app/backend/tests/test_new.py": 450}}
    assert not baseline_moves.quality(before, sneaked)


def test_the_guard_refuses_a_record_that_drops_or_raises_the_test_files():
    """covers: E11-F1-07/AC-3 — the take-in happens once: when the record names the test files, an after that drops
    test_file_lines, raises it, or drops it and adds a long test file is a loosened gate (lib/baseline_moves.py)."""
    before = {"complex": {}, "cognitive": {}, "long_files": {}, "duplicated_lines": 0, "limits": RECORDED}
    dropped = {k: v for k, v in RECORDED.items() if k != "test_file_lines"}
    assert baseline_moves.quality(before, before)  # unchanged: no loosening
    assert not baseline_moves.quality(before, {**before, "limits": dropped})
    assert not baseline_moves.quality(before, {**before, "limits": RECORDED | {"test_file_lines": 900}})
    sneaked = {**before, "limits": dropped, "long_files": {"app/backend/tests/test_new.py": 900}}
    assert not baseline_moves.quality(before, sneaked)
