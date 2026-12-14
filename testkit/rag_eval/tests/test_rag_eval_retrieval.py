from __future__ import annotations

import json
from pathlib import Path

import pytest
from rag_eval import EvalQuestion, hit_rate_at_k, load_questions

QUESTIONS = [
    EvalQuestion("q1", "refund?", "30 days", ("refund-policy",), "answerable"),
    EvalQuestion("q2", "rate?", "120", ("api-rate-limits", "getting-429-errors"), "answerable"),
    EvalQuestion("q3", "sso?", "yes", ("set-up-saml-sso",), "conflict"),
    EvalQuestion("q4", "discount?", "unknown", (), "unanswerable"),
]
RESULTS = {
    "refund?": ["refund-policy", "x"],
    "rate?": ["x", "y", "getting-429-errors"],
    "sso?": ["x", "y", "z"],
    "discount?": ["x"],
}


def retrieve(question: str, k: int) -> list[str]:
    return RESULTS[question][:k]


@pytest.mark.parametrize(("k", "rate", "misses"), [(1, 1 / 3, ("q2", "q3")), (3, 2 / 3, ("q3",))])
def test_rag_eval_hit_rate_at_k(k: int, rate: float, misses: tuple[str, ...]) -> None:
    result = hit_rate_at_k(QUESTIONS, retrieve, k)
    assert (result.rate, result.total, result.misses) == (pytest.approx(rate), 3, misses)


def test_rag_eval_load_questions(tmp_path: Path) -> None:
    path = tmp_path / "q.json"
    path.write_text(
        json.dumps([{"id": "q1", "question": "?", "answer": "!", "source_slugs": ["a"], "type": "t"}])
    )
    assert load_questions(path) == [EvalQuestion("q1", "?", "!", ("a",), "t")]
