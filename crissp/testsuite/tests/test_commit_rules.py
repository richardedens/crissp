"""The one table of the commit's rules (lib/commit_rules.py, E11-F11-02): the hook (staged) and crissp check (since)
run the same rules, gatekeep skipped in crissp's own checkout and every other rule held there, and every refusal in
one format: `<RULE-ID>: <where>: <what is wrong>. <what to do>.`"""

import sys
from pathlib import Path

import pytest
from first_kit import ORDERS, commit, files, refusal, shop
from gitrepo import git
from lizard_kit import planted

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import commit_rules
import touch

STAND_IN = "STAND-IN-01: app/backend/shop/orders.py::total: refused by the stand-in. Do what it says."
GATE = "GATE-01: .semgrepignore: a gate. Ask."


@pytest.fixture(autouse=True)
def no_real_lizard(monkeypatch):
    monkeypatch.setattr(touch, "run_lizard", planted(lambda files: {p: [] for p in files}))


def rule(name: str, line: str, engine_too: bool = True, kind: str = "refuse"):
    """A stand-in rule that says one line, whatever it is handed; what it was handed is in its check's seen."""

    def check(*args, **kwargs):
        check.seen.append(args)
        return [line]

    check.seen = []
    return commit_rules.Rule(name=name, check=check, engine_too=engine_too, kind=kind)


def engine(root: Path) -> None:
    """Make root look like crissp's own checkout (lib/guards.py is_engine)."""
    files(root, {"crissp/tool/server.py": "", "src/crissp/__init__.py": ""})


def test_a_refusal_is_rule_where_what_is_wrong_and_what_to_do():
    """covers: E11-F11-02/AC-6"""
    said = commit_rules.refusal("AI-SDLC-014", "app/a.py::f", "is new and no test reaches it", "Write its test first")
    assert said == "AI-SDLC-014: app/a.py::f: is new and no test reaches it. Write its test first."


def test_the_staged_table_holds_gatekeep_touch_and_structural_and_only_gatekeep_skips_the_engine():
    """covers: E11-F11-02/AC-9"""
    names = [r.name for r in commit_rules.STAGED]
    assert len(names) == 3
    assert any("gatekeep" in n for n in names) and any("touch" in n for n in names)
    assert any("structural" in n for n in names)
    assert {r.name: r.engine_too for r in commit_rules.STAGED} == {n: "gatekeep" not in n for n in names}
    assert {r.kind for r in commit_rules.STAGED} == {"refuse"}
    verdict = commit_rules.Verdict(refused=["a"], notes=["b"])
    assert verdict.refused == ["a"] and verdict.notes == ["b"]


def test_one_stand_in_rule_refuses_both_staged_and_since(tmp_path, monkeypatch):
    """covers: E11-F11-02/AC-9"""
    root, stand_in = tmp_path / "project", rule("stand-in", STAND_IN)
    base = shop(root)
    monkeypatch.setattr(commit_rules, "STAGED", (stand_in,))
    files(root, {"app/backend/shop/orders.py": ORDERS.replace("1", "2")})
    git(root, "add", "-A")
    assert commit_rules.staged(root).refused == [STAND_IN]
    commit(root)
    assert commit_rules.since(root, base).refused == [STAND_IN]
    assert len(stand_in.check.seen) == 2


def test_a_review_rule_is_a_note_in_since_and_never_refuses(tmp_path, monkeypatch):
    """covers: E11-F11-02/AC-9 (Rule.kind, A-12: refuse stops the commit or check, review is a note check shows)"""
    root = tmp_path / "project"
    base = shop(root)
    monkeypatch.setattr(commit_rules, "STAGED", (rule("review", STAND_IN, True, "review"),))
    files(root, {"app/backend/shop/orders.py": ORDERS.replace("1", "2")})
    commit(root)
    verdict = commit_rules.since(root, base)
    assert verdict.notes == [STAND_IN] and verdict.refused == []


def test_in_crissps_own_checkout_only_the_rule_without_engine_too_is_skipped(tmp_path, monkeypatch):
    """covers: E11-F11-02/AC-9"""
    root = tmp_path / "project"
    shop(root)
    engine(root)
    base = commit(root)
    held = (rule("gatekeep", GATE, False), rule("stand-in", STAND_IN))
    monkeypatch.setattr(commit_rules, "STAGED", held)
    files(root, {"app/backend/shop/orders.py": ORDERS.replace("1", "2")})
    git(root, "add", "-A")
    assert commit_rules.staged(root).refused == [STAND_IN]
    commit(root)
    assert commit_rules.since(root, base).refused == [STAND_IN]


def _unreached_and_loosened(root: Path) -> None:
    """A function no test reaches changed, and a gate loosened, both staged."""
    files(root, {"app/backend/shop/stock.py": "def left(a):\n    return a\n"})
    commit(root)
    files(root, {"app/backend/shop/stock.py": "def left(a):\n    return a - 1\n", ".semgrepignore": "app/\n"})
    git(root, "add", "-A")


def test_the_real_table_holds_crissps_own_checkout_except_for_gatekeep(tmp_path):
    """covers: E11-F11-02/AC-9, E11-F11-02/AC-6"""
    root = tmp_path / "project"
    shop(root)
    engine(root)
    _unreached_and_loosened(root)
    refused = commit_rules.staged(root).refused
    assert any(refusal(line, "app/backend/shop/stock.py::left") for line in refused), refused
    assert not any(".semgrepignore" in line for line in refused), refused


def test_the_real_table_holds_a_project_with_gatekeep_too(tmp_path):
    """covers: E11-F11-02/AC-9, E11-F11-02/AC-6"""
    root = tmp_path / "project"
    shop(root)
    _unreached_and_loosened(root)
    refused = commit_rules.staged(root).refused
    assert any(refusal(line, "app/backend/shop/stock.py::left") for line in refused), refused
    assert any(".semgrepignore" in line for line in refused), refused
