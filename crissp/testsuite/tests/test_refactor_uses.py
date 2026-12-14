"""E11-F10-04: uses(file, name), every caller of a component, hook or function with what it passes, and the unit's own
imports, hooks and API calls. The TypeScript side (frontend-lint/refactor/uses.mjs) is tested with the real compiler by
uses.test.mjs; here it is a stand-in answer, and what the tool makes of it: facts() for the pin tool, compact text for
an agent."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))

import refactor_node
import refactor_tools
import refactor_uses

CARD = {
    "name": "Card",
    "kind": "component",
    "file": "src/ui/Card.tsx",
    "uses": [
        {
            "file": "src/pages/Direct.tsx",
            "line": 4,
            "via": 'import { Card } from "../ui/Card"',
            "how": "jsx",
            "passes": {"title": '"Direct"', "tone": '"dark"'},
        },
        {
            "file": "src/pages/Renamed.tsx",
            "line": 6,
            "via": 'import { Card as Tile } from "@/ui"',
            "how": "jsx",
            "passes": {"...shared": "(spread)"},
        },
        {
            "file": "src/pages/Later.tsx",
            "line": 6,
            "via": 'lazy import("../ui/Card") as LazyCard',
            "how": "jsx",
            "passes": {},
        },
        {"file": "src/pages/Menu.tsx", "line": 9, "via": "this file", "how": "reference", "passes": {}},
    ],
    "importers": [
        {"file": "src/pages/Direct.tsx", "line": 1, "via": 'import { Card } from "../ui/Card"'},
        {"file": "src/ui/index.ts", "line": 1, "via": 'export { Card } from "./Card"'},
    ],
    "props": ["title", "tone", "footer"],
    "unpassed": ["footer"],
    "imports": ["react", "../api/client"],
    "hooks": ["useState", "useOrders"],
    "api": [{"call": "api.orders.list(title)", "line": 11}],
}


class Asked(list):
    """What the TypeScript side was asked, and what it answers (CARD unless set)."""

    answer = CARD


@pytest.fixture
def asked(tmp_path, monkeypatch):
    """The project's files, and a stand-in for the TypeScript side: what it was asked, and what it answers."""
    (tmp_path / "src" / "ui").mkdir(parents=True)
    (tmp_path / "src" / "ui" / "Card.tsx").write_text("export function Card() {}\n")
    (tmp_path / "app.py").write_text("def card(): ...\n")
    calls = Asked()

    def ask(root, script, request, tools=refactor_node.REAL):
        calls.append((root, script, request))
        return {"file": request["file"]} | calls.answer

    monkeypatch.setattr(refactor_node, "ask", ask)
    return calls


def test_the_tool_says_when_an_agent_calls_it():
    (tool,) = refactor_uses.TOOLS
    assert tool["name"] == "uses"
    assert "before splitting, moving or changing the props of a component" in tool["description"]
    schema = tool["inputSchema"]
    assert schema["required"] == ["file", "name"] and schema["additionalProperties"] is False


def test_the_registry_offers_it():
    loaded = refactor_tools.loaded()
    assert "uses" in [t["name"] for t in refactor_tools.tools(loaded)]


def test_facts_asks_the_typescript_side_and_keeps_the_pin_tools_keys(tmp_path, asked):
    """covers: E11-F10-04/AC-1, AC-2, AC-3 (facts: the uses, what each passes, the unit's own facts, for pin)"""
    found = refactor_uses.facts(tmp_path, "src/ui/Card.tsx", "Card")
    assert asked == [(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "Card"})]
    for key in ("uses", "unpassed", "imports", "hooks", "api"):
        assert found[key] == CARD[key]
    assert found["uses"][0]["passes"] == {"title": '"Direct"', "tone": '"dark"'}
    assert found["kind"] == "component" and found["importers"] == CARD["importers"]
    assert found["file"] == "src/ui/Card.tsx"


def test_a_missing_key_is_an_empty_list(tmp_path, asked):
    asked.answer = {}
    found = refactor_uses.facts(tmp_path, "src/ui/Card.tsx", "card")
    assert found["uses"] == found["unpassed"] == found["api"] == found["props"] == []
    assert found["kind"] == "function"


def test_an_absolute_path_inside_the_project_is_asked_from_its_folder(tmp_path, asked):
    said = refactor_uses.answer(tmp_path, "uses", {"file": str(tmp_path / "src" / "ui" / "Card.tsx"), "name": "Card"})
    assert asked[0][2]["file"] == "src/ui/Card.tsx"
    assert said.startswith("Card (component, src/ui/Card.tsx):")


@pytest.mark.parametrize(
    ("args", "said"),
    [
        ({"file": "src/ui/Card.tsx"}, "uses needs file and name"),
        ({"file": "", "name": "Card"}, "uses needs file and name"),
        ({"file": "src/ui/Card.tsx", "name": 3}, "uses needs file and name"),
        ({"file": "app.py", "name": "card"}, r"Python comes with E11-F10-10"),
        ({"file": "notes.md", "name": "x"}, r"uses reads \.ts, \.tsx, \.js, \.jsx, \.mjs and \.cjs"),
        ({"file": "src/ui/Gone.tsx", "name": "Gone"}, r"no file src/ui/Gone\.tsx in the project"),
        ({"file": "../outside.tsx", "name": "X"}, r"\.\./outside\.tsx is outside the project"),
    ],
)
def test_a_wrong_question_is_refused_before_node_runs(tmp_path, asked, args, said):
    with pytest.raises(ValueError, match=said):
        refactor_uses.answer(tmp_path, "uses", args)
    assert asked == []


def test_the_answer_names_every_use_what_it_passes_and_the_units_own_facts(tmp_path, asked):
    """An import a listed use came through is not said twice; a re-export is.

    covers: E11-F10-04/AC-1, AC-2, AC-3 (every use with its import, what it passes, the props no caller passes, its
    imports, hooks and API calls)
    """
    said = refactor_uses.answer(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "Card"})
    assert said.splitlines() == [
        "Card (component, src/ui/Card.tsx): 4 uses in 4 files",
        'src/pages/Direct.tsx:4 via import { Card } from "../ui/Card": title="Direct", tone="dark"',
        'src/pages/Renamed.tsx:6 via import { Card as Tile } from "@/ui": ...shared (spread)',
        'src/pages/Later.tsx:6 via lazy import("../ui/Card") as LazyCard: no props',
        "src/pages/Menu.tsx:9 via this file: as a value, not called",
        'imported or re-exported: src/ui/index.ts:1 export { Card } from "./Card"',
        "props no caller passes: footer",
        "its imports: react, ../api/client",
        "its hooks: useState, useOrders",
        "its API calls: api.orders.list(title) (line 11)",
    ]


def test_a_function_says_arguments_and_parameters(tmp_path, asked):
    """covers: E11-F10-04/AC-2 (a hook's arguments, the parameters no call passes)"""
    call = {"file": "src/a.ts", "line": 2, "via": "this file", "how": "call", "passes": {}}
    asked.answer = {"kind": "hook", "uses": [call], "unpassed": ["page"]}
    said = refactor_uses.answer(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "useOrders"}).splitlines()
    assert said[0] == "useOrders (hook, src/ui/Card.tsx): 1 use in 1 file"
    assert said[1] == "src/a.ts:2 via this file: no arguments"
    assert "parameters no call passes: page" in said
    assert "its imports: none" in said and "its API calls: none" in said


def test_a_name_used_nowhere_is_answered_as_such(tmp_path, asked):
    """covers: E11-F10-04/AC-4"""
    asked.answer = {"kind": "component", "unpassed": ["text"], "importers": CARD["importers"]}
    said = refactor_uses.answer(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "Badge"}).splitlines()
    assert said[0] == "Badge (component, src/ui/Card.tsx) is used nowhere in the project"
    assert not any(line.startswith("props no caller passes") for line in said)
    assert said[1] == (
        'imported or re-exported: src/pages/Direct.tsx:1 import { Card } from "../ui/Card"; '
        'src/ui/index.ts:1 export { Card } from "./Card"'
    )


def _many(count, passes):
    return [
        {"file": f"src/use{i}.tsx", "line": i, "via": "this file", "how": "jsx", "passes": passes} for i in range(count)
    ]


def test_many_uses_stay_compact(tmp_path, asked):
    """covers: E11-F10-04/AC-1 (many uses: counted, never silently dropped)"""
    passes = {f"prop{i}": "x" * 50 for i in range(9)}
    importers = [{"file": f"src/i{i}.ts", "line": 1, "via": "export { Card }"} for i in range(20)]
    asked.answer = CARD | {"uses": _many(40, passes), "importers": importers, "imports": [f"m{i}" for i in range(30)]}
    said = refactor_uses.answer(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "Card"})
    assert len(said) < 1700
    listed = said.count("src/use")
    assert 1 <= listed < refactor_uses.MOST_USES
    assert f"… and {40 - listed} more uses" in said
    assert "+4 more" in said and "+14 more" in said and "+20 more" in said
    assert "x" * 50 not in said


def test_at_most_fifteen_uses_are_listed(tmp_path, asked):
    """covers: E11-F10-04/AC-1 (the uses past fifteen are counted)"""
    asked.answer = CARD | {"uses": _many(40, {})}
    said = refactor_uses.answer(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "Card"})
    assert said.count("src/use") == refactor_uses.MOST_USES == 15
    assert "… and 25 more uses" in said


def test_a_plain_functions_arguments_by_parameter_and_the_parameter_no_call_passes(tmp_path, asked):
    """covers: E11-F10-04/AC-1, AC-2 (a plain function, used through a renamed re-export and a renamed import: what
    uses.mjs answers for fixtures/uses/src/money/price.ts)"""
    through = {"file": "src/shop/Total.tsx", "line": 7, "how": "call"}
    asked.answer = {
        "kind": "function",
        "uses": [
            through | {"via": 'import { cost } from "."', "passes": {"amount": "amount", "currency": '"USD"'}},
            through | {"via": 'import { price as raw } from "../money/price"', "passes": {"amount": "3"}},
        ],
        "props": ["amount", "currency", "rounding"],
        "unpassed": ["rounding"],
    }
    said = refactor_uses.answer(tmp_path, "uses", {"file": "src/ui/Card.tsx", "name": "price"}).splitlines()
    assert said[0] == "price (function, src/ui/Card.tsx): 2 uses in 1 file"
    assert said[1] == 'src/shop/Total.tsx:7 via import { cost } from ".": amount=amount, currency="USD"'
    assert said[2] == 'src/shop/Total.tsx:7 via import { price as raw } from "../money/price": amount=3'
    assert "parameters no call passes: rounding" in said
