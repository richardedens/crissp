"""E12-F1-02 (D-08): each item names the standards that apply, and crissp loads exactly those rules for it, never the
whole standard. lib/standards.py reads the rules (ID, level, text, chapter) from crissp/standards, selects them by ID,
family or chapter, and reads an item's Standards line from the backlog."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lib"))
import standards

ENGINE = Path(__file__).resolve().parents[2]

API = """# 04 — API layer

## Contract first

- **[API-001] MUST** Every HTTP API has an OpenAPI 3.1 spec in `api/openapi.yaml`.
  The spec is the source of truth. guard: `api.spec-matches-code`

## Security per endpoint

- **[API-SEC-001] MUST** Every operation declares authentication and the required
  permission in the spec.
- **[API-SEC-002] MUST** Authorization is enforced in the application layer.

```yaml
- **[NOT-A-RULE] MUST** inside a code block
```
"""
TENANCY = """# 07 — Multi-tenancy

- **[MT-DB-001] MUST** Every tenant-owned table has `tenant_id NOT NULL`.
- **[MT-DB-002] MUST NOT** connect as the table owner.
- **[MT-CACHE-001] SHOULD** Cache keys are namespaced by tenant.
"""
EPIC = """# E2 · Shop

## E2-F1 · Orders                                                                         [todo]
Why        orders

### E2-F1-01 · Invoices per tenant                                                       [todo] [M]
Why        a reason
Standards  MT-DB-*, API-SEC-002,
           04
Depends    —

### E2-F1-02 · Planned before D-08                                                       [todo] [S]
Why        old
Depends    —

### E2-F1-03 · Its Standards line ends the file                                         [todo] [S]
Standards  07,
           API-001"""


@pytest.fixture
def shop(tmp_path):
    folder = tmp_path / "crissp/standards"
    folder.mkdir(parents=True)
    (folder / "04-api.md").write_text(API)
    (folder / "07-multi-tenancy.md").write_text(TENANCY)
    (folder / "README.md").write_text("- **[README-001] MUST** not a chapter\n")
    (tmp_path / "crissp/backlog").mkdir(parents=True)
    (tmp_path / "crissp/backlog/E2-shop.md").write_text(EPIC)
    return tmp_path


def ids(rules) -> list[str]:
    return [r.id for r in rules]


def test_the_rules_are_read_with_their_level_text_and_chapter(shop):
    rules = standards.rules(shop)
    assert ids(rules) == ["API-001", "API-SEC-001", "API-SEC-002", "MT-DB-001", "MT-DB-002", "MT-CACHE-001"]
    first = rules[0]
    assert (first.level, first.chapter) == ("MUST", "04-api")
    assert first.text == (
        "Every HTTP API has an OpenAPI 3.1 spec in `api/openapi.yaml`. The spec is the source of truth. guard: "
        "`api.spec-matches-code`"
    )
    assert rules[4].level == "MUST NOT"


def test_rules_are_selected_by_id_family_and_chapter_and_the_unknown_said(shop):
    rules = standards.rules(shop)
    found, unknown = standards.select(rules, "mt-db-*, API-SEC-002; 04 XX-9 MT-CACHE-001")
    assert ids(found) == ["API-001", "API-SEC-001", "API-SEC-002", "MT-DB-001", "MT-DB-002", "MT-CACHE-001"]
    assert unknown == ["XX-9"]
    assert ids(standards.select(rules, "07-multi-tenancy")[0]) == ["MT-DB-001", "MT-DB-002", "MT-CACHE-001"]
    for none in ("", "—", "-", "none"):
        assert standards.select(rules, none) == ([], [])


def test_an_items_standards_line_is_read_from_the_backlog(shop):
    assert standards.of_item(shop, "e2-f1-01") == "MT-DB-*, API-SEC-002, 04"
    assert standards.of_item(shop, "E2-F1-02") is None  # planned before D-08: no line
    assert standards.of_item(shop, "E2-F1-03") == "07, API-001"
    assert standards.of_item(shop, "E9-F9-09") is None


def test_the_rules_are_rendered_within_a_budget_and_the_rest_counted(shop):
    rules = standards.select(standards.rules(shop), "API-SEC-*, MT-DB-*")[0]
    full = standards.render(rules)
    assert full.splitlines()[0] == "[API-SEC-001] MUST Every operation declares authentication and the required " + (
        "permission in the spec. (04-api)"
    )
    assert len(full.splitlines()) == 4
    text, rest = standards.within(rules, len(full.splitlines()[0]) + 1)
    assert text == full.splitlines()[0] and rest == 3
    assert standards.within(rules, 10_000) == (full, 0)


def test_for_an_item_says_its_rules_or_why_there_are_none(shop):
    said = standards.for_item(shop, "E2-F1-01")
    assert said.startswith("E2-F1-01: 5 rules of the standard (crissp/standards)") and "[MT-DB-002] MUST NOT" in said
    assert "names no standards" in standards.for_item(shop, "E2-F1-02")
    assert "not in the backlog" in standards.for_item(shop, "E9-F9-09")


def test_a_project_without_the_standard_has_no_rules(tmp_path):
    assert standards.rules(tmp_path) == []
    assert "no engineering standard" in standards.for_refs(tmp_path, "MT-DB-*")


def test_the_shipped_standard_is_read_whole_and_every_id_is_unique():
    rules = standards.rules(ENGINE.parent)
    assert len(rules) > 200
    assert len({r.id for r in rules}) == len(rules)
    assert {r.level for r in rules} <= {"MUST", "MUST NOT", "SHOULD", "MAY"}
    assert all(r.text and r.chapter[:2].isdigit() for r in rules)
