"""The judge's plumbing, with a stand-in model; its agreement with people is measured in project 6."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

import pytest
from rag_eval import RUBRIC, judge_answer, judge_messages

from llmkit import ChatResult, StructuredOutputError


class Canned:
    model = "canned"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.seen: list[Any] = []

    def chat(self, messages: list[Any], **_: Any) -> ChatResult:
        self.seen.append(messages)
        return ChatResult(text=self.replies.pop(0), model=self.model)

    def stream(self, messages: list[Any], **_: Any) -> Iterator[str]:
        yield self.chat(messages).text


def test_rag_eval_judge_sends_the_rubric_and_parses_the_verdict() -> None:
    client = Canned('{"reason": "Right number.", "score": 5}')
    verdict = judge_answer(client, "Rate limit?", "120 per minute", "120 per minute [1].")
    assert (verdict.score, verdict.reason) == (5, "Right number.")
    assert client.seen[0][0]["content"] == RUBRIC


def test_rag_eval_judge_messages_hold_question_reference_and_answer() -> None:
    user = judge_messages("Q?", "R.", "A.")[1]["content"]
    assert user == "QUESTION: Q?\nREFERENCE: R.\nANSWER: A."


def test_rag_eval_an_out_of_range_score_is_repaired_once_then_rejected() -> None:
    client = Canned('{"reason": "x", "score": 9}', '{"reason": "x", "score": 7}')
    with pytest.raises(StructuredOutputError):
        judge_answer(client, "Q?", "R.", "A.")
