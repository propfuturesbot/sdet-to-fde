"""Thumbs, edits as a quality signal, and the pipeline from a production failure to a golden-set case."""

from __future__ import annotations

import json
from pathlib import Path

from eval_runner import load_golden
from helios_ops.feedback import (
    DraftRecord,
    FeedbackStore,
    ProductionFailure,
    append_cases,
    edit_ratio,
    to_golden_case,
)


def test_edit_ratio() -> None:
    assert edit_ratio("Thanks, your refund is on its way.", "Thanks, your refund is on its way.") == 0.0
    assert edit_ratio("one two three four", "five six seven eight") == 1.0
    assert 0 < edit_ratio("Your refund is on its way.", "Your refund was sent today.") < 1


def store_with_drafts() -> FeedbackStore:
    store = FeedbackStore()
    for i in range(4):
        store.register(
            DraftRecord(f"d{i}", "acc_0001", f"question {i}", "We will refund you today.", "m", False)
        )
    store.rate("d0", thumbs_up=True)
    store.rate("d1", thumbs_up=False)
    store.sent("d0", "We will refund you today.")
    store.sent("d1", "We will refund you today. Sorry for the wait.")
    store.sent("d2", "Refunds take five days; I have started yours.")
    return store


def test_summary_counts_ratings_and_edits() -> None:
    summary = store_with_drafts().summary()
    assert (summary.thumbs_up, summary.thumbs_down, summary.sent, summary.heavy_edits) == (1, 1, 3, 1)
    assert 0 < summary.mean_edit_ratio < 1


def test_failures_are_thumbs_down_or_rewritten_drafts_with_the_agents_reply() -> None:
    failures = store_with_drafts().failures()
    assert [(f.input["question"], f.expected) for f in failures] == [
        ("question 1", "We will refund you today. Sorry for the wait."),
        ("question 2", "Refunds take five days; I have started yours."),
    ]


TAG_FAILURE = ProductionFailure(
    feature="tag",
    input={"id": 10008, "account_id": "acc_0001", "subject": "Partial refund", "body": "Mail jo@example.com"},
    observed="billing",
    expected="refund",
)


def test_a_failure_becomes_a_masked_golden_case() -> None:
    case = to_golden_case(TAG_FAILURE)
    assert case.id.startswith("prod-") and case.expected == "refund"
    assert case.input["body"] == "Mail [EMAIL]"
    assert case.tags == ("production", "tag")


def test_the_same_failure_twice_is_one_case_and_the_file_stays_a_valid_golden_set(tmp_path: Path) -> None:
    golden = tmp_path / "golden.jsonl"
    case = to_golden_case(TAG_FAILURE)
    assert append_cases(golden, [case, case]) == 1
    assert append_cases(golden, [to_golden_case(TAG_FAILURE)]) == 0
    [loaded] = load_golden(golden)
    assert loaded == case
    assert "example.com" not in golden.read_text()
    assert json.loads(golden.read_text())["input"]["id"] == 10008
