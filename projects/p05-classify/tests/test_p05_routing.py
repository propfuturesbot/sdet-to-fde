"""Model routing with fake models: escalate on an invalid answer or low confidence, and say who answered."""

from __future__ import annotations

from p05_fakes import PII_TICKET, FakeClient, tag_json
from ticket_ai.routing import Router


def router(small_reply: str) -> tuple[Router, FakeClient, FakeClient]:
    small = FakeClient(small_reply, model="qwen3:1.7b")
    strong = FakeClient(tag_json("refund", 0.95), model="qwen3:4b")
    return Router(small, strong, min_confidence=0.6), small, strong


def test_a_confident_small_model_answers_alone() -> None:
    r, _, strong = router(tag_json("refund", 0.9))
    routed = r.classify(PII_TICKET)
    assert (routed.model, routed.escalated, routed.reason) == ("qwen3:1.7b", False, "")
    assert strong.seen == [] and len(routed.calls) == 1


def test_low_confidence_escalates_to_the_strong_model() -> None:
    r, _, strong = router(tag_json("billing", 0.3))
    routed = r.classify(PII_TICKET)
    assert (routed.tag.label, routed.model, routed.escalated) == ("refund", "qwen3:4b", True)
    assert routed.reason == "low confidence 0.30"
    assert [c.model for c in routed.calls] == ["qwen3:1.7b", "qwen3:4b"]


def test_an_invalid_answer_escalates_without_a_repair_turn() -> None:
    r, small, _ = router("I think this is about money")
    routed = r.classify(PII_TICKET)
    assert routed.escalated and routed.reason == "invalid answer from the small model"
    assert len(small.seen) == 1  # escalating is the repair
