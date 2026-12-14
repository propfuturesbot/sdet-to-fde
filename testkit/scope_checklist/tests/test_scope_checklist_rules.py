import pytest
from scope_checklist import Requirement, run_checklist
from scope_checklist.rules import Target, metric_key, parse_target, words

GOOD = {
    "owner": "Maya Chen",
    "metric": "median first-response time, hours",
    "target": "<= 4 hours",
    "how_we_test": "replay the seed and compute the median",
}


def req(req_id: str = "R1", title: str = "Draft replies", **fields: str) -> Requirement:
    return Requirement(id=req_id, title=title, line=1, fields={**GOOD, **fields})


def found(*reqs: Requirement) -> set[str]:
    return {f.code for f in run_checklist(reqs)}


def test_a_good_requirement_passes() -> None:
    assert run_checklist([req()]) == []


def test_no_requirements_is_a_finding() -> None:
    assert [f.code for f in run_checklist([])] == ["no-requirements"]


@pytest.mark.parametrize("owner", ["", "TBD", "?", "the team", "Everyone"])
def test_missing_or_collective_owner(owner: str) -> None:
    assert found(req(owner=owner)) == {"no-owner"}


@pytest.mark.parametrize(
    ("metric", "target"),
    [("", "<= 4 hours"), ("response time", ""), ("response time", "lower than today"), ("happiness", "8")],
)
def test_unmeasurable(metric: str, target: str) -> None:
    assert "unmeasurable-requirement" in found(req(metric=metric, target=target))


@pytest.mark.parametrize("how", ["", "TBD", "ask the agents if they like it"])
def test_untestable(how: str) -> None:
    assert found(req(how_we_test=how)) == {"untestable-requirement"}


def test_vague_words_are_whole_tokens() -> None:
    assert found(req(title="A seamless, user-friendly and FASTER inbox")) == {"vague-word"}
    assert found(req(title="Breakfast is not a vague word")) == set()  # "fast" inside a word does not count


def test_tokenizer_keeps_hyphenated_words() -> None:
    assert words("User-friendly, ASAP!") == ["user-friendly", "asap"]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (">= 60%", Target(low=60)),
        ("at least 1,200 tickets", Target(low=1200)),
        ("no more than 4 hours", Target(high=4)),
        ("under $10.50", Target(high=10.5)),
        ("0%", Target(low=0, high=0)),
        ("down 30%", Target(direction=-1)),
        ("better than today", None),
    ],
)
def test_parse_target(text: str, expected: Target | None) -> None:
    assert parse_target(text) == expected


def test_metric_key_ignores_case_units_and_notes() -> None:
    assert metric_key("Median First-Response Time (English), hours") == "median first response time"


def test_hidden_conflict_same_metric_opposite_targets() -> None:
    a = req("R2", metric="share of refunds closed without an agent, %", target=">= 60%")
    b = req("R3", metric="Share of refunds closed without an agent", target="0%")
    (finding,) = run_checklist([a, b])
    assert finding.code == "hidden-conflict"
    assert finding.requirement_ids == ("R2", "R3")


def test_opposite_directions_conflict_but_compatible_ranges_do_not() -> None:
    assert found(req("R1", target="up 10%"), req("R2", target="down 5%")) == {"hidden-conflict"}
    assert found(req("R1", target="<= 4 hours"), req("R2", target="<= 6 hours")) == set()


def test_declared_conflict_needs_a_resolution() -> None:
    a = req("R1", target=">= 60%", conflicts_with="R2")
    b = req("R2", target="0%")
    assert found(a, b) == {"unresolved-conflict"}
    resolved = req("R1", target=">= 60%", conflicts_with="R2", resolution="Maya and Tom agreed: drafts only")
    assert found(resolved, b) == set()


def test_declared_conflict_with_an_unknown_requirement() -> None:
    assert found(req(conflicts_with="R9", resolution="agreed")) == {"unresolved-conflict"}
