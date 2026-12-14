"""E3-F4-01: the Backlog tab of the Tests dashboard has its own sub-tabs (Board, Findings, Decisions, Moves) under its
counts, the chosen one in the address (#backlog/<sub-tab>), and alone of the dashboard's pages it uses the window's
width. Rendered by node from stand-in data, the way test_dashboard_page.py renders the page; the decided decisions come
from collect.py."""

import re
from pathlib import Path

import pytest
import test_collect
import test_dashboard_page as page

ENGINE = Path(__file__).resolve().parents[2]
SUBTABS = ("Board", "Findings", "Decisions", "Moves")
BUTTON = re.compile(r"<button\b([^>]*)>(.*?)</button>", re.DOTALL)
collect = test_collect.collect  # the collect.py fixture: the module configured for a product in tmp_path


@pytest.fixture
def render(monkeypatch):
    """page.render, and besides what the page shows, the tab the page marks on its main element (data-tab)."""
    told = page.STAND_IN.replace(
        '"@hash": location.hash,', '"@hash": location.hash, "@tab": els["#view"]?.dataset.tab ?? null,'
    )
    monkeypatch.setattr(page, "STAND_IN", told)
    return page.render


def a_backlog() -> dict:
    """The backlog of page.full(), with findings open and closed in mixed order and a decided decision."""
    backlog = page.a_backlog()
    backlog["findings"] = [
        {"id": "F-1", "seen": "cart", "observation": "slow", "goes_to": "E1-F1-01", "file": "FINDINGS.md"},
        {"id": "F-2", "seen": "pay", "observation": "odd", "goes_to": "fixed in 1.0", "file": "FINDINGS.md"},
        {
            "id": "F-3<q>",
            "seen": "<i>menu</i>",
            "observation": "<img src=x onerror=alert(1)>",
            "goes_to": "<u>later</u>",
        },
    ]
    backlog["findings"][2]["file"] = "FINDINGS.md"
    backlog["decided"] = [{"id": "D-0<em>", "decision": "Use <script>x</script> **sqlite**", "date": "<kbd>2026</kbd>"}]
    backlog["decided"][0]["file"] = "DECISIONS.md"
    return backlog


def data() -> dict:
    return {**page.full(), "backlog": a_backlog()}


def shown(view: dict) -> str:
    """Everything the page shows, every element together."""
    return "\n".join(v for k, v in view.items() if k.startswith("#") and isinstance(v, str))


def subtabs(html: str) -> dict[str, str]:
    """The sub-tab buttons the page shows: their name (the button's first word) and their attributes."""
    found = {}
    for attrs, label in BUTTON.findall(html):
        name = re.sub(r"<[^>]+>", " ", label).split()
        if "data-sub=" in attrs and name:
            found[name[0]] = attrs
    return found


def chosen(html: str) -> list[str]:
    return [name for name, attrs in subtabs(html).items() if 'aria-selected="true"' in attrs]


def test_the_backlog_tab_shows_four_sub_tabs_under_its_counts_board_by_default(render):
    """covers: E3-F4-01/AC-1. Opened on #backlog the tab shows its counts, then the four sub-tabs, Board chosen, and
    only the board: no findings, decisions or moves beside it."""
    view = render(data(), "#backlog")
    tabs = subtabs(view["#view"])
    assert list(tabs) == list(SUBTABS)
    assert chosen(view["#view"]) == ["Board"]
    assert view["#view"].index('class="card kpi"') < view["#view"].index("data-sub=")  # under its counts
    assert "E1 · Shop" in view["#lanes"]  # the board, as today
    everything = shown(view)
    assert "Moved recently" not in everything and "Which <b>db</b>?" not in everything
    assert "F-1" not in everything and "D-0" not in everything


@pytest.mark.parametrize("sub", ["findings", "decisions", "moves"])
def test_a_sub_tab_shows_only_its_own_content(render, sub):
    """covers: E3-F4-01/AC-1. Another sub-tab chosen: it alone is marked, and the board's lanes are not drawn."""
    view = render(data(), f"#backlog/{sub}")
    assert chosen(view["#view"]) == [sub.capitalize()]
    assert "E1 · Shop" not in shown(view) and view.get("#lanes", "") == ""


ADDRESSES = [("#backlog/findings", "Findings"), ("#backlog/decisions", "Decisions"), ("#backlog/moves", "Moves")]
ADDRESSES += [("#backlog/board", "Board"), ("#backlog/nope", "Board"), ("#backlog/", "Board"), ("#board", "Board")]


@pytest.mark.parametrize(("address", "sub"), ADDRESSES)
def test_the_address_opens_the_sub_tab_it_names_and_an_unknown_one_opens_the_board(render, address, sub):
    """covers: E3-F4-01/AC-2. A reload or a link with #backlog/<sub-tab> opens that sub-tab; an unknown one, none, and
    the links that name the board as before (#board, from the top bar and the complexity page) open Board."""
    view = render(data(), address)
    assert chosen(view["#view"]) == [sub]
    assert ">Backlog<" in view["#tabs"] and re.search(r'aria-selected="true">Backlog<', view["#tabs"])


def test_choosing_a_sub_tab_puts_it_in_the_address_and_shows_it(render):
    """covers: E3-F4-01/AC-2. A click on a sub-tab (its button carries data-sub) writes #backlog/<sub-tab> into the
    address and draws that sub-tab."""
    click = [["click", {"[data-sub]": {"dataset": {"sub": "decisions"}}}]]
    view = render(data(), "#backlog", click)
    assert view["@hash"] == "#backlog/decisions"
    assert chosen(view["#view"]) == ["Decisions"] and "D-0" in shown(view)


def test_findings_lists_every_finding_open_first_with_where_seen_what_and_where_it_goes(render):
    """covers: E3-F4-01/AC-3. Every finding with its number, where seen, what and where it goes; the open ones (F-1,
    F-3) before the one closed with a fix (F-2), whatever their order in the data."""
    everything = shown(render(data(), "#backlog/findings"))
    for text in ("F-1", "cart", "slow", "E1-F1-01", "F-2", "pay", "odd", "fixed in 1.0", "F-3"):
        assert text in everything
    assert max(everything.index("F-1"), everything.index("F-3")) < everything.index("F-2")


@pytest.mark.parametrize(("query", "kept"), [("F-2", "F-2"), ("CART", "F-1"), ("odd", "F-2"), ("e1-f1", "F-1")])
def test_the_findings_search_narrows_by_number_where_seen_what_or_where_it_goes(render, query, kept):
    """covers: E3-F4-01/AC-3. The search (#fq) keeps the findings whose number, where seen, what or where it goes holds
    the text, in any case; the others are not shown."""
    everything = shown(render(data(), "#backlog/findings", values={"#fq": query}))
    assert kept in everything
    assert all(f not in everything for f in ("F-1", "F-2", "F-3") if f != kept)


def test_findings_are_escaped(render):
    """covers: E3-F4-01/AC-7. A finding's texts are shown, never run: the markup in them is escaped."""
    everything = shown(render(data(), "#backlog/findings"))
    assert "<img src=x" not in everything and "&lt;img src=x onerror=alert(1)&gt;" in everything
    assert "<i>menu</i>" not in everything and "&lt;i&gt;menu&lt;/i&gt;" in everything
    assert "<u>later</u>" not in everything and "&lt;u&gt;later&lt;/u&gt;" in everything  # where it goes
    assert "F-3<q>" not in everything and "F-3&lt;q&gt;" in everything  # its number


def test_the_findings_search_from_the_address_is_escaped(render):
    """covers: E3-F4-01/AC-7. The search a link carries (#backlog/findings?q=...) is put into the input escaped: an
    address can never close the input's value and add markup."""
    view = render(data(), '#backlog/findings?q="><img src=x onerror=alert(1)>')
    assert 'value="&quot;&gt;&lt;img src=x onerror=alert(1)&gt;"' in view["#view"]
    assert "<img src=x" not in shown(view)


def test_decisions_lists_the_open_ones_first_then_the_decided_ones_each_with_its_number_and_text(render):
    """covers: E3-F4-01/AC-4, AC-7. The open decision (D-1, its **bold** as today) before the decided one (D-0), each
    with its number and its text, escaped."""
    everything = shown(render(data(), "#backlog/decisions"))
    assert "D-1" in everything and "Which <b>db</b>?" in everything
    assert "D-0" in everything and "&lt;script&gt;x&lt;/script&gt;" in everything and "<script>" not in everything
    assert everything.index("D-1") < everything.index("D-0")
    assert "D-0<em>" not in everything and "D-0&lt;em&gt;" in everything  # its number
    assert "<kbd>" not in everything and "&lt;kbd&gt;2026&lt;/kbd&gt;" in everything  # its date


@pytest.mark.parametrize("address", ["#board?q=E1-F1-01", "#backlog?q=E1-F1-01", "#backlog/board?q=E1-F1-01"])
def test_a_link_with_a_search_opens_the_board_searched(render, address):
    """covers: E3-F4-01/AC-1, AC-2. The Complexity page links a PBI as /dashboard/#board?q=<PBI> (cx-table.js): the
    Backlog tab opens on its Board sub-tab, chosen, with that search in #bq, and the lanes hold that PBI alone (the
    stand-in's input holds what the browser put there from the markup)."""
    view = render(data(), address, values={"#bq": "E1-F1-01"})
    assert chosen(view["#view"]) == ["Board"]
    assert re.search(r'id="bq"[^>]*value="E1-F1-01"', view["#view"])
    assert "E1-F1-01" in view["#lanes"] and "E1-F1-02" not in view["#lanes"]


def test_moves_lists_the_newest_moves_as_the_page_shows_them_today(render):
    """covers: E3-F4-01/AC-5. The newest moves, each with the PBI, its title, the step and where it was committed."""
    everything = shown(render(data(), "#backlog/moves"))
    assert "Moved recently" in everything
    assert '<code>E1-F1-01</code> <span class="mtitle">Add</span>' in everything
    assert '<span class="st-todo">todo</span> → <span class="st-doing">doing</span>' in everything
    assert '<b class="st-review">not committed</b>' in everything


def test_the_sub_tabs_are_buttons_a_keyboard_reaches_with_the_chosen_one_marked(render):
    """covers: E3-F4-01/AC-7. Each sub-tab is a button (a keyboard reaches it: no tabindex="-1", not disabled) with
    aria-selected, true on the chosen one alone."""
    tabs = subtabs(render(data(), "#backlog/moves")["#view"])
    assert list(tabs) == list(SUBTABS)
    for name, attrs in tabs.items():
        assert 'tabindex="-1"' not in attrs and "disabled" not in attrs
        assert f'aria-selected="{str(name == "Moves").lower()}"' in attrs


def test_the_page_marks_its_main_element_with_the_backlog_tab_only_there(render):
    """covers: E3-F4-01/AC-6. The page marks main (#view) data-tab="backlog" on the Backlog tab, so the width rule
    applies there alone; on another tab, and after going from the Backlog tab to another, it does not."""
    assert render(data(), "#backlog/findings")["@tab"] == "backlog"
    assert render(data(), "#board")["@tab"] == "backlog"
    assert render(data(), "#tests")["@tab"] != "backlog"
    assert render(data(), "")["@tab"] != "backlog"
    away = [["click", {"[data-go]": {"dataset": {"go": "tests", "q": ""}}}]]
    assert render(data(), "#backlog", away)["@tab"] != "backlog"


RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
SCOPED = re.compile(r"""\[data-tab=["']?backlog["']?\]""")


def rules(css: str) -> list[tuple[str, str]]:
    """(selector, declarations) of every rule, those inside a media query too (its selector without the @media)."""
    return [(sel.split("{")[-1].strip(), body) for sel, body in RULE.findall(re.sub(r"/\*.*?\*/", "", css, flags=re.S))]


def test_only_the_backlog_tab_drops_the_shared_cap_and_keeps_the_padding():
    """covers: E3-F4-01/AC-6. The dashboard's CSS lifts main's 1320-pixel cap only under main[data-tab="backlog"],
    without touching its padding; the shared look keeps the cap for every other page, and no other rule of the
    dashboard lifts it; the board's five columns share the width."""
    look = (ENGINE / "look" / "look.css").read_text(encoding="utf-8")
    assert re.search(r"(^|\n)main\s*\{[^}]*max-width:\s*1320px", look)
    css = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ENGINE / "testsuite" / "dashboard").glob("*.css")))
    capped = [
        (sel, body) for sel, body in rules(css) if "max-width" in body and re.search(r"(^|[\s,])(main|#view)", sel)
    ]
    lifted = [(sel, body) for sel, body in capped if SCOPED.search(sel)]
    assert lifted, "no rule lifts main's cap on the Backlog tab"
    for sel, body in lifted:
        assert all(SCOPED.search(part) for part in sel.split(",")), sel  # every selector of it scoped
        assert re.search(r"max-width:\s*(none|unset|initial|100%)", body) and "padding" not in body
    assert capped == lifted  # no unscoped rule changes main's width
    board = dict(rules(css)).get(".board-head, .board", "")
    assert re.search(r"grid-template-columns:\s*repeat\(5,\s*minmax\(\d+px,\s*1fr\)\)", board)


def test_collect_gives_the_board_the_decided_decisions(collect):
    """covers: E3-F4-01/AC-4. The board's data holds the decided decisions (struck in DECISIONS.md) apart from the open
    ones, each with its number, its decision and its date (a row written without its date has an empty one); the
    open ones stay as they were."""
    b = collect.ROOT / "crissp" / "backlog"
    test_collect._write(b / "E1-quality.md", "# E1 · Quality\n\n### E1-01 · The gate   [doing] [M]\nWhy        x\n")
    test_collect._write(
        b / "DECISIONS.md",
        "| # | Question | Options | Recommendation |\n|---|---|---|---|\n| D-04 | Which db? | a or b | **b** |\n\n"
        "| # | Decision | Date |\n|---|---|---|\n| ~~D-01~~ | A private repository. | 2026-10-23 |\n"
        "| ~~D-02~~ | b) as recommended | 2026-12-10 |\n| ~~D-03~~ | x |\n",
    )
    board = collect._backlog()
    assert [d["id"] for d in board["decisions"]] == ["D-04"]
    assert board["decided"] == [
        {
            "id": "D-01",
            "decision": "A private repository.",
            "date": "2026-10-23",
            "file": "crissp/backlog/DECISIONS.md",
        },
        {"id": "D-02", "decision": "b) as recommended", "date": "2026-12-10", "file": "crissp/backlog/DECISIONS.md"},
        {"id": "D-03", "decision": "x", "date": "", "file": "crissp/backlog/DECISIONS.md"},
    ]
