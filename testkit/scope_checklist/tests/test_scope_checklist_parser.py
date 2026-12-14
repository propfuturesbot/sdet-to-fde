from scope_checklist import parse_scope

LIST_SCOPE = """\
# Scope

## Problem
- Not a requirement: this list is outside the Requirements section.

## Requirements

- **R1**: Draft first replies
  - Owner: Maya Chen
  - Metric: median first-response time, hours
  - Target: <= 4 hours
  - How we test: replay the seed and compute
    the median from created_at to first reply
- Untitled id gets one by position
  - **Owner:** Tom Reyes

## Risks
- Also not a requirement.
"""

TABLE_SCOPE = """\
### Requirements

| ID | Requirement | Owner | Metric | Target | How we test | Conflicts with |
|---|---|---|---|---|---|---|
| R7 | Refunds stay human | Tom Reyes | refunds without approval, % | 0% | audit log query | R1 |
"""


def test_list_items_become_requirements_with_fields() -> None:
    reqs = parse_scope(LIST_SCOPE)
    assert [r.id for r in reqs] == ["R1", "R2"]
    first = reqs[0]
    assert first.title == "Draft first replies"
    assert first.line == 8
    assert first.get("owner") == "Maya Chen"
    assert first.get("target") == "<= 4 hours"


def test_wrapped_field_value_is_joined() -> None:
    how = parse_scope(LIST_SCOPE)[0].get("how_we_test")
    assert how == "replay the seed and compute the median from created_at to first reply"


def test_bold_field_names_and_missing_ids() -> None:
    second = parse_scope(LIST_SCOPE)[1]
    assert second.title == "Untitled id gets one by position"
    assert second.get("owner") == "Tom Reyes"
    assert second.get("metric") == ""


def test_lists_outside_the_requirements_section_are_ignored() -> None:
    assert all("Not a requirement" not in r.title for r in parse_scope(LIST_SCOPE))
    assert parse_scope("# Notes\n- R1: a wish\n  - Owner: x\n") == []


def test_table_rows_become_requirements() -> None:
    (req,) = parse_scope(TABLE_SCOPE)
    assert (req.id, req.title) == ("R7", "Refunds stay human")
    assert req.get("how_we_test") == "audit log query"
    assert req.get("conflicts_with") == "R1"
