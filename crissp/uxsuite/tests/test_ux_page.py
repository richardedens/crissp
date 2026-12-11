"""E11-F8-01: what the UX suite's page shows and does, pinned before its script was split per tab: every tab drawn
from one example state, and the clicks, keys and forms a product owner uses, each with what it writes to the API and
what the top bar says. The page runs in node with a stand-in for the browser (page_kit)."""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from page_kit import run, state, text


def shown(hash_: str, **changes) -> str:
    return text(run(state(**changes), 'keep("v");', hash_=hash_)[0]["view"])


def test_the_overview_counts_the_walks_the_team_and_the_verdicts():
    kept = run(state(), 'keep("v");')[0]
    seen = text(kept["view"])
    assert "Walks 3 http://localhost:5173" in seen and "The team 1 / 3 1 of 3 at work." in seen
    assert "Waiting 1 round checkout" in seen and "Verdicts 6 yours" in seen and "A shop for tests." in seen
    assert "2 screenshot(s) · stuck · 2 round(s) running · 2 design(s) failed No round yet." in seen
    assert "Shoot it first: crissp/ux.sh --shoot checkout" in seen
    finished = state()
    finished["walks"][0]["rounds"] = finished["walks"][0]["rounds"][:1]
    assert "1 round(s) done · 2 design(s) failed average 6.0 1 must Mostly clear." in text(
        run(finished, 'keep("v");')[0]["view"]
    )
    assert kept["stamp"] == "1 of 3 at work." and 'aria-selected="true">Overview' in kept["tabs"]


def test_the_map_shows_every_screen_and_filters_the_gaps():
    seen = shown("#map")
    assert "Screens 3 in 2 area(s)" in seen and "Not reached 1" in seen and "No walk 2" in seen
    assert "Mapped 2026-12-01 08:00" in seen and "1 test screenshot(s) skipped" in seen
    assert seen.index("Home") < seen.index("Cart") < seen.index("Account")  # by area, in the order found
    assert "crawl E2E test" in seen and "Walks: first-visit" in seen and "Tests: test_home" in seen
    assert "phone · crawl ⤢ laptop · E2E test ⤢" in seen and "no picture" in seen
    gaps = shown("#map?show=gaps")
    assert "Account" in gaps and "Cart" not in gaps and "Home" not in gaps
    unwalked = shown("#map?show=unwalked")
    assert "Account" in unwalked and "Cart" in unwalked and "Home" not in unwalked
    assert "The product is not mapped yet" in shown("#map", map=None)


def test_discovery_shows_the_job_map_and_what_is_missing():
    seen = shown("#jobs")
    assert seen.startswith("Ask for a discovery round Every persona tries their own jobs on the 3 mapped screens.")
    assert (
        seen.index("Discovery 3")
        < seen.index("Discovery 2 running on it")
        < seen.index("Discovery 1 · 2026-12-01 07:00")
    )
    assert "1 done 1 hard 1 impossible" in seen and "Return (inferred) no page" in seen
    assert "gave up at /account" in seen and "/ → /cart" in seen
    assert "Returns design requested A way back. For Sam · Return · fits at /account Its designs (1) →" in seen
    assert "Rejected rejected" in seen and "Faster pay Fewer steps. For the team" in seen
    assert "Map the product first" in shown("#jobs", map=None) and "No discovery round yet." in shown(
        "#jobs", discovery=None
    )


def test_a_round_shows_the_scores_the_debate_and_the_advice():
    seen = shown("#rounds")
    assert "Round 1 done 2026-12-01T09:00:00 average 6.0 Sam 7 Mo 5 Ada n/a Mostly clear." in seen
    assert "The debate: 2 first look(s), 2 answer(s)" in seen and "Good fast" in seen
    assert "blocker No price laptop 1 ⤢ where" in seen and "major Small" in seen and "minor Minor one phone 7" in seen
    assert "Ideas an idea titled {&quot;x&quot;:1}" in seen
    assert "Answers, round 1" in seen and "Answers, round 2" in seen
    assert "disagrees with Mo on “size”: fits" in seen and "disagrees with the others on “colour”" in seen
    assert "agrees plain" in seen and "agrees Ada: calm" in seen and "changed their mind {&quot;a&quot;:1}" in seen
    assert "Everyone agreed (1)" in seen and "Where they disagree (2) Colour Sam: fine Bare" in seen
    assert "Asked by Sam, Mo · laptop 1 ⤢ · rule 08-acc" in seen and "Asked by the team · phone 9" in seen
    assert "Round 2 running started The debate appears here as the team writes it." in seen
    assert "laptop 1 · Home 3 measured" in seen and "phone timed out" in seen
    assert "No round yet. Ask for a round" in shown("#rounds?walk=checkout")
    assert "Round 1 queued" in shown("#rounds?walk=need-walk") and "No walks yet." in shown("#rounds", walks=[])


def test_a_design_shows_before_and_after_and_what_was_built():
    seen = shown("#proposals")
    assert "Design 2 failed broke" in seen and "Design 1: Calmer done approve E2-F1-01 on the board" in seen
    assert "What was built · shot 2026-12-02 10:00 sent back not yet" in seen and "Built · what people see now" in seen
    assert "must Price up seen" in seen and "Open questions Which blue?" in seen and "Focus: the price" in seen
    assert (
        "The moderator's check (Ada) ready Good. must Contrast fixed should Size still open Still stands Icons" in seen
    )
    checkout = shown("#proposals?walk=checkout")
    assert (
        "Design 1 done reject" in checkout and "No screenshot of this walk yet: crissp ux --shoot checkout" in checkout
    )
    assert "The moderator wrote no check of this design." in checkout
    need = run(state(), 'keep("v");', hash_="#proposals?walk=need-walk&device=phone")[0]["view"]
    assert 'class="frame tall"' in need and 'data-device="phone" aria-pressed="true">Phone' in need
    assert "Once it is built, shoot the walk again" in text(need) and "not-ready" in text(need)


def test_the_team_and_the_rules_with_their_forms():
    team = shown("#team")
    assert "crissp/uxsuite/team.json for now" in team and "Sam desktop engineer Reads states. Jobs Buy Return" in team
    assert "Mo mobile off student" in team and "Ada moderator both" in team and "Switch on" in team
    assert "A new persona" in shown("#team?edit=new") and "Edit Sam" in shown("#team?edit=tech")
    rules = shown("#rules")
    assert "(the first change moves them out of PRINCIPLES.md)" in rules and "proposed should Calm" in rules
    assert "You agreed with this on 2 screens: First visit, First visit." in rules
    assert "Your verdict on all its advice: disagree" in rules
    assert "Measured by the browser: Tap targets under 44 × 44 (phone) No visible focus" in rules
    form = run(state(), 'keep("v");', hash_="#rules?edit=08-acc")[0]["view"]
    assert 'name="m:tap-targets" checked' in form and 'name="m:overflow" >' in form
    assert "No rules yet: add the first one." in shown("#rules", rules=[], proposed=[])


def test_the_review_puts_the_must_advice_first_and_opens_the_first_open_item():
    kept = run(state(), 'keep("v");', hash_="#review")[0]
    seen = text(kept["view"])
    assert "0 of 3 screen(s) accepted 1 wait for you" in seen
    assert seen.index("Say the price") < seen.index("Bigger button") < seen.index("Calmer later · by rule 08-acc")
    assert "Waits for you: accept what was built" in seen and "Built · phone 1 · Home" in seen
    assert "1/5 Say the price This advice Its screen Its area 1 Agree 2 Disagree… 3 Later" in seen
    assert "s for" in seen and 'data-id="first-visit/r1/a1" data-key-n="1"' in kept["view"]
    on_rule = run(state(), 'keep("v");', hash_="#review?walk=first-visit&i=1&scope=rule")[0]["view"]
    assert 'data-scope="rule" aria-pressed="true"' in on_rule and 'data-id="rule/08-acc"' in on_rule
    assert "now: disagree" in text(on_rule) and '<b class="m1">' not in on_rule and "<b>m1</b>" in on_rule
    design = text(run(state(), 'keep("v");', hash_="#review?walk=first-visit&i=3")[0]["view"])
    assert "4/5 Design 1: Calmer · now: approve 1 Approve 2 Again, with… 3 Reject…" in design
    checkout = text(run(state(), 'keep("v");', hash_="#review?walk=checkout")[0]["view"])
    assert "Nothing to decide here." in checkout and "Ask for a design" in checkout
    assert "No walks yet" in shown("#review", review={**state()["review"], "screens": []})


def test_the_review_keys_move_between_screens_and_items():
    kept = run(
        state(),
        'await key("ArrowRight"); keep("r"); await key("ArrowDown"); keep("d"); await key("ArrowLeft"); keep("l");'
        'await key("ArrowDown"); keep("d2"); await key("ArrowUp"); keep("u"); await key("s"); keep("s");'
        'await key("ArrowRight", {metaKey: true}); keep("meta");',
        hash_="#review",
    )
    hashes = [k["hash"] for k in kept]
    assert hashes[:5] == [
        "#review?walk=checkout",
        "#review?walk=checkout",  # nothing to decide there: no item to move to
        "#review?walk=first-visit",
        "#review?walk=first-visit&i=1",
        "#review?walk=first-visit&i=0",
    ]
    assert hashes[5] == "#review?walk=first-visit&i=0&scope=screen" and hashes[6] == hashes[5]


def test_a_verdict_by_key_asks_why_and_moves_on_to_the_next_open_item():
    kept = run(
        state(),
        'await key("2"); keep("why");',
        hash_="#review?walk=first-visit&i=1",
        ask=["too big"],
        post={"api/verdict": [{"moved": True, "pbi": "E2-F1-01", "finding": "F-9"}]},
    )[0]
    assert kept["posts"] == [
        {"path": "api/verdict", "body": {"id": "first-visit/r1/a0", "verdict": "disagree", "reason": "too big"}}
    ]
    assert kept["hash"] == "#review?walk=first-visit&i=0" and kept["stamp"] == "E2-F1-01 moved to doing, F-9 written"


@pytest.mark.parametrize(
    ("answer", "says"),
    [
        ({"rule": "10-calm"}, "Rule 10-calm written: it holds from the next round"),
        ({"moved": True, "pbi": "E2-F1-01"}, "E2-F1-01 moved to review"),
        ({"not_moved": "E2-F1-01 is not on the board"}, "E2-F1-01 is not on the board"),
        ({"walk": "need-2", "queued": 1}, "Design requested: need-2 (waits in the queue)"),
        ({"pbi": "E2-F1-02"}, "Approved: E2-F1-02 is on the board"),
        ({"started": {"kind": "proposal"}}, "The next design has started"),
        ({"queued": 2}, "The next design waits in the queue"),
        ({}, "Saved"),
        ({"error": "not today"}, "not today"),
    ],
)
def test_the_top_bar_says_what_a_verdict_did(answer, says):
    kept = run(
        state(),
        """await click('[data-verdict="accept"]'); keep("v");""",
        hash_="#proposals",
        post={"api/verdict": [answer]},
    )[0]
    assert kept["posts"][0]["body"] == {"id": "first-visit#v1/built", "verdict": "accept", "reason": ""}
    assert kept["stamp"] == says


def test_an_approval_with_a_remark_needs_the_remark():
    kept = run(
        state(),
        """await click('[data-verdict="approve-remark"]'); keep("empty");
        await click('[data-verdict="approve-remark"]'); keep("cancelled");
        await click('[data-verdict="approve-remark"]'); keep("said");
        await click('[data-verdict="redo"]'); keep("redo");""",
        hash_="#proposals",
        ask=["  ", None, "keep the blue", "less grey"],
    )
    assert kept[0]["posts"] == [] and kept[1]["posts"] == []
    assert kept[2]["posts"][0]["body"] == {"id": "first-visit#v1", "verdict": "approve", "reason": "keep the blue"}
    assert kept[3]["posts"][0]["body"] == {"id": "first-visit#v1", "verdict": "redo", "reason": "less grey"}


def test_a_request_asks_what_a_design_should_focus_on():
    kept = run(
        state(),
        """await click('[data-request="round"][data-walk="checkout"]'); keep("round");
        await click('[data-request="proposal"][data-walk="checkout"]'); keep("design");
        await click('[data-request="proposal"][data-walk="checkout"]'); keep("cancelled");
        await click('[data-request="round"][data-walk="first-visit"]'); keep("refused");""",
        ask=["the price", None],
        post={
            "api/request": [
                {"started": {"kind": "round", "version": 1, "walk": "checkout"}},
                {"queued": 2, "why": "the team is busy"},
                {"error": "a round runs already"},
            ]
        },
    )
    assert kept[0]["posts"][0]["body"] == {"kind": "round", "walk": "checkout", "focus": ""}
    assert kept[0]["stamp"] == "Started: round 1 of checkout"
    assert (
        kept[1]["posts"][0]["body"]["focus"] == "the price"
        and kept[1]["stamp"] == "Queued as number 2: the team is busy"
    )
    assert kept[2]["posts"] == [] and kept[3]["stamp"] == "a round runs already"


def test_a_persona_and_a_rule_switch_and_are_removed_on_the_second_click():
    kept = run(
        state(),
        """await click('[data-toggle="persona"][data-id="phone"]'); keep("toggle");
        const first = node('[data-remove="persona"][data-id="tech"]'); await first.click(); keep("once");
        await first.click(); keep("twice");
        await go("#rules"); await click('[data-toggle="rule"][data-id="08-acc"]'); keep("rule");""",
        hash_="#team",
    )
    toggled = kept[0]["posts"][0]
    assert toggled["path"] == "api/persona" and toggled["body"]["persona"]["key"] == "phone"
    assert toggled["body"]["persona"]["on"] is True and kept[0]["stamp"] == "phone is on now"
    assert kept[1]["posts"] == []
    assert (
        kept[2]["posts"] == [{"path": "api/persona", "body": {"remove": "tech"}}] and kept[2]["stamp"] == "Removed tech"
    )
    assert kept[3]["posts"][0]["body"]["rule"]["on"] is False and kept[3]["stamp"] == "08-acc is off now"


def test_a_saved_form_sends_its_ticks_and_the_checks_the_browser_measures():
    kept = run(
        state(),
        """await submit('form[data-form="rule"]', {title: "Acc", severity: "must", text: "t", on: "on",
                                                   "m:overflow": "on", "m:focus-visible": "on"}); keep("rule");
        await go("#team?edit=new");
        await submit('form[data-form="persona"]', {name: "Zed", role: "r", device: "both", brief: "", jobs: "a"});
        keep("persona");""",
        hash_="#rules?edit=08-acc",
    )
    assert kept[0]["posts"][0]["body"] == {
        "rule": {
            "title": "Acc",
            "severity": "must",
            "text": "t",
            "on": True,
            "measure": ["overflow", "focus-visible"],
            "id": "08-acc",
        }
    }
    assert kept[0]["stamp"] == "Saved Acc" and kept[0]["hash"] == "#rules"
    assert kept[1]["posts"][0]["body"] == {
        "persona": {
            "name": "Zed",
            "role": "r",
            "device": "both",
            "brief": "",
            "jobs": "a",
            "on": False,
            "moderator": False,
        }
    }
    assert kept[1]["hash"] == "#team"


def test_the_viewer_shows_before_after_or_both_and_zooms_by_key():
    kept = run(
        state(),
        """await click('[data-view="design"][data-mode="both"]'); keep("both");
        await key("1"); keep("before"); await key("+"); keep("zoom"); await key("0"); keep("fit");
        await click('[data-mode-to="after"]'); keep("after");
        el("#viewer").close(); await key("2"); keep("closed");""",
        hash_="#proposals?walk=need-walk",
    )
    both, before, _, _, after, closed = (k["viewer"] for k in kept)
    assert both["title"] == "A need · design 1: Returns" and both["layout"] == "viewer-body two"
    assert 'data-mode-to="both" aria-pressed="true"' in both["modes"] and "<iframe" in both["body"]
    assert before["layout"] == "viewer-body one" and "need-walk/laptop/01.png" in before["body"]
    assert "<iframe" in after["body"] and "<img" not in after["body"] and closed is None


def test_a_shot_opens_enlarged_with_what_the_browser_measured():
    kept = run(
        state(),
        """await click('[data-view="shot"][data-device="laptop"]'); keep("shot"); el("#viewer").close();
        await go("#map"); await click('[data-view="map"][data-i="1"]'); keep("map");""",
        hash_="#rounds",
    )
    shot, mapped = kept[0]["viewer"], kept[1]["viewer"]
    assert shot["title"] == "First visit · laptop 1 · Home" and shot["modes"] == ""
    assert (
        'style="left:0.6944444444444444%;top:2.2222222222222223%;width:20.833333333333332%;height:2%"' in shot["body"]
    )
    assert (
        "Text that overflows cut 06-fit The primary action below the fold Pay is low 01-fold" in text(shot["body"])
        and "(not on the first screen)" in shot["body"]
    )
    assert mapped["title"] == "Home · / · laptop, E2E test"


def test_a_deep_link_from_the_board_opens_the_design():
    kept = run(state(), 'keep("v");', hash_="#proposal=first-visit%23v1")[0]
    assert 'aria-selected="true">Designs' in kept["tabs"] and kept["said"] == ["scrolled to p-first-visit#v1"]


def test_a_broken_configuration_or_a_silent_suite_says_so():
    assert "The configuration is wrong: walks/x.json: bad" in shown("", error="walks/x.json: bad")
    assert "The UX suite does not answer: no answer" in shown("", __down=True)


def test_the_poll_redraws_only_what_changed_and_never_under_a_form():
    kept = run(
        state(),
        """el("#view").innerHTML = "kept"; poll(); await settle(); keep("same");
        state.team.text = "changed"; poll(); await settle(); keep("changed");
        await go("#team?edit=new"); state.team.text = "again"; poll(); await settle(); keep("form");""",
    )
    assert kept[0]["view"] == "kept" and kept[1]["stamp"] == "changed" and "Walks 3" in text(kept[1]["view"])
    assert kept[2]["stamp"] == "changed"


def test_the_page_loads_its_scripts_from_its_own_folder():
    page = (Path(__file__).resolve().parents[1] / "web" / "index.html").read_text()
    for src in re.findall(r'<script src="([^"]+)"></script>', page):
        assert src.startswith("../../look/") or (Path(__file__).resolve().parents[1] / "web" / src).is_file()
