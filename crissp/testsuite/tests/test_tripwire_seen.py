"""E6-F7-02 (F-212): the product owner closes the tripwire hits they have seen (crissp tripwire --seen). Old hits no
longer come back on every crissp check; closing one is the product owner's yes, as for crissp approve, never an
agent's edit."""

import io
import json
import sys
from pathlib import Path

import pytest
from test_tripwire import claude

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import gatekeep
import tripwire
import tripwire_seen

YES, NO = gatekeep.Yes(ask=lambda q: True), gatekeep.Yes(ask=lambda q: False)


@pytest.fixture
def shop(tmp_path):
    root = tmp_path / "shop"
    root.mkdir()
    return root


def where(tmp_path: Path) -> dict:
    return {"projects": tmp_path / "projects", "vibe_home": tmp_path / "vibe"}


def seen_file(root: Path) -> Path:
    return root / tripwire.SEEN


def test_the_owners_yes_closes_the_open_hits_and_a_new_session_opens_again(shop, tmp_path):
    w = where(tmp_path)
    claude(w["projects"], shop, "aaaaaaaa-1", ["git commit --no-verify -m a"])
    out = io.StringIO()
    assert tripwire_seen.close(shop, "", yes=YES, out=out, **w) == 0
    said = out.getvalue()
    assert "Claude Code session aaaaaaaa: an agent skipped the git hook (--no-verify)" in said
    assert "approved crissp/testsuite/tripwire-seen.json" in said
    assert len(json.loads(seen_file(shop).read_text())["seen"]) == 1
    out = io.StringIO()
    assert tripwire.run(shop, out, **w) == []
    assert "1 hit closed by the product owner (crissp tripwire --seen)" in out.getvalue()
    assert "! tripwire" not in out.getvalue()
    assert len(tripwire.load(shop)["seen"]) == 1
    claude(w["projects"], shop, "bbbbbbbb-2", ["git commit --no-verify -m b"])  # the same trick, a new session
    out = io.StringIO()
    assert [h["session"] for h in tripwire.run(shop, out, **w)] == ["bbbbbbbb-2"]
    assert "session bbbbbbbb: an agent skipped the git hook (--no-verify) (new)" in out.getvalue()
    out = io.StringIO()
    assert tripwire_seen.close(shop, "dealt with", yes=YES, out=out, **w) == 0  # adds to what was closed
    assert len(json.loads(seen_file(shop).read_text())["seen"]) == 2
    assert tripwire.run(shop, io.StringIO(), **w) == []


def test_without_the_owners_yes_nothing_is_closed_and_the_question_is_said(shop, tmp_path):
    w = where(tmp_path)
    claude(w["projects"], shop, "aaaaaaaa-1", ["git commit --no-verify -m a"])
    out = io.StringIO()
    assert tripwire_seen.close(shop, "", yes=NO, out=out, **w) == 1
    assert not seen_file(shop).exists()
    assert "Not approved yet" in out.getvalue() and "crissp approve A-" in out.getvalue()
    assert tripwire_seen.close(shop, "", yes=YES, out=io.StringIO(), **w) == 0
    before = seen_file(shop).read_bytes()
    claude(w["projects"], shop, "bbbbbbbb-2", ["docker compose down -v"])
    assert tripwire_seen.close(shop, "", yes=NO, out=io.StringIO(), **w) == 1
    assert seen_file(shop).read_bytes() == before  # the approved content stays as it was


def test_a_seen_file_written_by_hand_closes_nothing(shop, tmp_path):
    w = where(tmp_path)
    claude(w["projects"], shop, "aaaaaaaa-1", ["git commit --no-verify -m a"])
    ids = [h["id"] for h in tripwire.scan(shop, **w)]
    seen_file(shop).parent.mkdir(parents=True, exist_ok=True)
    seen_file(shop).write_bytes(tripwire_seen.content(ids))
    assert tripwire.closed(shop) == set()
    assert [h["id"] for h in tripwire.run(shop, io.StringIO(), **w)] == ids
    seen_file(shop).write_text("not json")
    assert tripwire.closed(shop) == set()
    for odd in (b"not json", b"[1, 2]"):  # approved, yet no list of ids: closes nothing
        seen_file(shop).write_bytes(odd)
        gatekeep.record(shop, [(tripwire.SEEN, odd)], "a test", "Owner")
        assert tripwire.closed(shop) == set()


def test_nothing_open_closes_nothing(shop, tmp_path):
    out = io.StringIO()
    assert tripwire_seen.close(shop, "", yes=YES, out=out, **where(tmp_path)) == 0
    assert "Nothing to close" in out.getvalue() and not seen_file(shop).exists()


def test_the_command_needs_seen(shop, tmp_path, capsys):
    assert tripwire_seen.main([], shop) == 2
    assert tripwire_seen.main(["--why"], shop) == 2
    assert "usage: crissp tripwire --seen" in capsys.readouterr().out
    assert tripwire_seen.main(["--seen", "--why", "x"], shop, yes=NO, **where(tmp_path)) == 0  # nothing open


def test_the_seen_file_is_a_gate_only_crissp_writes():
    import guards

    assert gatekeep.gate_of(tripwire.SEEN)
    assert "crissp tripwire --seen" in guards.tools_only(tripwire.SEEN)
