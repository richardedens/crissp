"""E12-F2-06: what crissp approve test approves (lib/approved_tests.py, pure): an item's test files, the cases per
criterion, the hash of their normalised content, what is shown before the yes, the entries it writes, and the entries
it could not have written (a planted approval)."""

import base64
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import approved_tests as at
import signed

ITEM = "E2-F1-03"
CASES = {
    "cases": [
        {"item": ITEM, "criterion": "AC-1", "request": {"method": "GET", "path": "/orders"}, "expect": {"status": 200}},
        {"item": ITEM, "criterion": "AC-2", "request": {"method": "GET", "path": "/x"}, "expect": {"status": 404}},
    ]
}
JOURNEY = {"mockup": "orders", "criteria": [{"criterion": "AC-1", "steps": ["Open Orders", "See the list"]}]}
SEED = bytes(range(32))


def project(tmp_path: Path) -> Path:
    (tmp_path / "tests" / "api").mkdir(parents=True)
    (tmp_path / "tests" / "ui").mkdir(parents=True)
    (tmp_path / "tests" / "api" / f"{ITEM}.json").write_text(json.dumps(CASES, indent=1) + "\n")
    (tmp_path / "tests" / "ui" / f"{ITEM}-orders.json").write_text(json.dumps(JOURNEY, indent=1) + "\n")
    (tmp_path / "tests" / "ui" / "E2-F1-04.json").write_text("{}\n")  # another item's
    return tmp_path


def test_an_items_tests_are_its_api_cases_and_its_journeys(tmp_path):
    root = project(tmp_path)
    assert at.paths(root, ITEM) == [f"tests/api/{ITEM}.json", f"tests/ui/{ITEM}-orders.json"]
    assert at.paths(root, "E9-F9-09") == []


def test_ids_are_checked():
    assert at.valid(ITEM, "AC-2") and at.valid(ITEM, "")
    assert not at.valid("E2-F1", "") and not at.valid(ITEM, "2") and not at.valid("../x", "")


def test_the_hash_is_of_the_normalised_content():
    assert at.normalised(b"a  \r\nb\t\r\n\n\n") == b"a\nb\n"
    assert at.digest(b'{\r\n "a": 1  \r\n}') == at.digest(b'{\n "a": 1\n}\n')
    assert at.digest(b'{"a": 1}') != at.digest(b'{"a": 2}')


def test_the_cases_of_a_criterion_are_every_object_that_names_it():
    data = json.dumps(CASES).encode()
    assert [c["expect"]["status"] for c in at.cases(data)["AC-1"]] == [200]
    assert sorted(at.cases(data)) == ["AC-1", "AC-2"]
    assert at.cases(json.dumps(JOURNEY).encode())["AC-1"][0]["steps"] == ["Open Orders", "See the list"]
    assert at.cases(b"not json") == {} and at.cases(b'[1, {"criterion": 3}]') == {}


def test_wanted_is_one_approval_per_file_and_criterion(tmp_path):
    root = project(tmp_path)
    every = at.wanted(root, ITEM, "")
    assert [(w.path, w.criterion) for w in every] == [
        (f"tests/api/{ITEM}.json", "AC-1"),
        (f"tests/api/{ITEM}.json", "AC-2"),
        (f"tests/ui/{ITEM}-orders.json", "AC-1"),
    ]
    one = at.wanted(root, ITEM, "AC-2")
    assert [(w.path, w.criterion) for w in one] == [(f"tests/api/{ITEM}.json", "AC-2")]
    assert one[0].sha256 == at.digest((root / "tests" / "api" / f"{ITEM}.json").read_bytes())
    assert at.wanted(root, ITEM, "AC-9") == []


def test_what_is_shown_is_the_cases_and_the_hash(tmp_path):
    root = project(tmp_path)
    shown = at.shown(at.wanted(root, ITEM, ""))
    assert f"{ITEM} AC-1: tests/api/{ITEM}.json (sha256 " in shown
    assert '"path": "/orders"' in shown and '"status": 404' in shown and "See the list" in shown
    assert at.digest((root / "tests" / "api" / f"{ITEM}.json").read_bytes())[:12] in shown


def test_the_entries_name_item_criterion_path_hash_route_and_time(tmp_path):
    root = project(tmp_path)
    (one,) = at.wanted(root, ITEM, "AC-2")
    said = at.Said(route="terminal", by="Owner", at="2026-12-11T10:00:00+01:00")
    assert at.entries([one], said) == [
        {
            "kind": "test",
            "item": ITEM,
            "criterion": "AC-2",
            "path": f"tests/api/{ITEM}.json",
            "sha256": one.sha256,
            "route": "terminal",
            "by": "Owner",
            "at": "2026-12-11T10:00:00+01:00",
        }
    ]
    signed_said = at.Said(route="DevOS", by="Pat", at="2026-12-11T10:00:00+00:00", signed="tok")
    assert at.entries([one], signed_said)[0]["signed"] == "tok"


def test_a_new_entry_replaces_the_one_for_the_same_test_and_keeps_the_rest():
    gate = {"file": "pyproject.toml", "sha256": "x", "why": "w"}
    old = {"kind": "test", "item": ITEM, "criterion": "AC-1", "path": "p", "sha256": "old"}
    other = {"kind": "test", "item": ITEM, "criterion": "AC-2", "path": "p", "sha256": "o"}
    new = {**old, "sha256": "new"}
    assert at.merged([gate, old, other], [new]) == [gate, other, new]


# --- a planted approval: a kind-test entry crissp approve could not have written ---


def entry(root: Path, **over) -> dict:
    (one,) = at.wanted(root, ITEM, "AC-1")[:1]
    said = at.Said(route="Claude Code", by="Owner", at="2026-12-11T10:00:00+01:00")
    return at.entries([one], said)[0] | over


def approvals_data(items) -> bytes:
    return json.dumps({"approvals": list(items)}).encode()


def changes_of(*new: dict, old: tuple = ()) -> list:
    return [(at.APPROVALS, approvals_data(old) if old else None, approvals_data(new))]


def read(root: Path):
    return lambda rel: (root / rel).read_bytes() if (root / rel).is_file() else None


def test_an_entry_crissp_approve_wrote_is_no_forgery(tmp_path):
    root = project(tmp_path)
    good = entry(root)
    assert at.forged(changes_of(good), read(root), []) == []
    assert at.forged([("other.json", None, b"{}")], read(root), []) == []  # approvals.json unchanged
    assert at.forged(changes_of(good, old=(good,)), read(root), []) == []  # held over, not new


def test_a_planted_approval_is_named(tmp_path):
    root = project(tmp_path)
    for planted, says in (
        (entry(root, sha256="0" * 64), "is not the content of"),
        (entry(root, route="my own"), "no signature"),
        (entry(root, at=""), "not one crissp approve writes"),
        (entry(root, criterion="all"), "not one crissp approve writes"),
        (entry(root, path="tests/api/gone.json"), "is not the content of"),
    ):
        (said,) = at.forged(changes_of(planted), read(root), [])
        assert says in said and planted["path"] in said and "crissp approve test" in said, said


def test_a_platforms_route_holds_only_with_its_signature(tmp_path):
    root = project(tmp_path)
    key = base64.b64encode(signed.public_key(SEED)).decode()
    good = entry(root, route="DevOS")
    token = signed.make({"files": {good["path"]: good["sha256"]}, "via": "DevOS"}, SEED)
    assert at.forged(changes_of(good | {"signed": token}), read(root), [("DevOS", key)]) == []
    other = signed.make({"files": {good["path"]: good["sha256"]}, "via": "DevOS"}, bytes(range(1, 33)))
    for bad in (good, good | {"signed": other}, good | {"signed": token, "route": "Other"}):
        (said,) = at.forged(changes_of(bad), read(root), [("DevOS", key)])
        assert "no signature" in said
    wrong_file = signed.make({"files": {good["path"]: "1" * 64}, "via": "DevOS"}, SEED)
    (said,) = at.forged(changes_of(good | {"signed": wrong_file}), read(root), [("DevOS", key)])
    assert "no signature" in said


def test_an_approvals_file_that_is_not_json_plants_nothing(tmp_path):
    root = project(tmp_path)
    assert at.forged([(at.APPROVALS, None, b"nope")], read(root), []) == []
    assert at.forged([(at.APPROVALS, None, None)], read(root), []) == []
