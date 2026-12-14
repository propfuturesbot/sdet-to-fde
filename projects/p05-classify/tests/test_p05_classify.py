"""Classification with fake models: the label set is enforced, a repair turn fixes a bad answer."""

from __future__ import annotations

import pytest
from p05_fakes import PII_TICKET, FakeClient, tag_json
from ticket_ai.classify import LABELS, classify
from ticket_ai.prompts import load_prompt

from llmkit import StructuredOutputError


def test_a_valid_answer_becomes_a_tag() -> None:
    tag, result = classify(FakeClient(tag_json("refund", 0.9)), PII_TICKET)
    assert (tag.label, tag.priority, tag.language, tag.confidence) == ("refund", "normal", "fr", 0.9)
    assert result.model == "fake"


def test_the_label_set_is_the_seeds_eight_topics() -> None:
    assert set(LABELS) == {"login", "sso", "billing", "refund", "integration", "bug", "data", "howto"}


@pytest.mark.catches("free-text-label")
@pytest.mark.parametrize("label", ["account_access", "other", "Refund"])
def test_valid_json_with_a_made_up_label_is_rejected(label: str) -> None:
    with pytest.raises(StructuredOutputError):
        classify(FakeClient(tag_json(label)), PII_TICKET)


@pytest.mark.catches("free-text-label")
def test_a_made_up_label_gets_one_repair_turn() -> None:
    client = FakeClient(tag_json("payments"), tag_json("refund"))
    tag, _ = classify(client, PII_TICKET)
    assert tag.label == "refund"
    assert len(client.seen) == 2 and "not valid" in str(client.seen[1][-1]["content"])


@pytest.mark.parametrize(
    "bad", ["not json", tag_json(confidence=1.7), tag_json(language="French"), tag_json(priority="p1")]
)
def test_broken_answers_are_rejected(bad: str) -> None:
    with pytest.raises(StructuredOutputError):
        classify(FakeClient(bad), PII_TICKET)


def test_prompts_are_loaded_by_name_and_version() -> None:
    assert "Pick exactly one label" in load_prompt("classify", "v1")
    with pytest.raises(FileNotFoundError, match="classify v9"):
        load_prompt("classify", "v9")
