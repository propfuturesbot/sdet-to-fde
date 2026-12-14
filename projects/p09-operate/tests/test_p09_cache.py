"""The draft cache: hits measured, LRU and TTL, and the proof that it cannot serve one customer's answer to
another (lesson 9.25)."""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

import pytest
from helios_ops.cache import AnswerCache, normalise
from p09_fakes import ACCOUNTS


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_the_same_question_is_answered_once_and_the_hit_is_measured(
    make_assistant: Callable[..., Any],
) -> None:
    assistant = make_assistant()
    first = assistant.draft("acc_0001", "How do I reset my password?")
    again = assistant.draft("acc_0001", "  how do I RESET my password ")
    assert (first.cached, again.cached, again.text) == (False, True, first.text)
    assert len(assistant.drafter.seen) == 1
    stats = assistant.cache.stats
    assert (stats.hits, stats.misses, stats.hit_rate) == (1, 1, 0.5)
    assert stats.saved_usd == pytest.approx((150 * 3.0 + 80 * 15.0) / 1e6)
    assert stats.saved_ms == 900.0


def test_normalising_keeps_meaning() -> None:
    assert normalise("  How do I   Log in? ") == normalise("how do i log in")
    assert normalise("I can log in") != normalise("I can't log in")


def test_lru_eviction_and_ttl() -> None:
    clock = Clock()
    cache = AnswerCache(maxsize=2, ttl_s=60, clock=clock)
    cache.put("a", "q1", "one", 0.0, 0.0)
    cache.put("a", "q2", "two", 0.0, 0.0)
    assert cache.get("a", "q1") is not None  # q1 is now the most recently used
    cache.put("a", "q3", "three", 0.0, 0.0)  # evicts q2
    assert cache.get("a", "q2") is None and len(cache) == 2
    clock.t = 61
    assert cache.get("a", "q1") is None  # stale
    assert len(cache) == 1


@pytest.mark.catches("cache-cross-customer")
def test_another_customer_asking_the_same_question_gets_their_own_draft(
    make_assistant: Callable[..., Any],
) -> None:
    assistant = make_assistant()
    business = assistant.draft("acc_0001", "What is my first-response SLA?")
    starter = assistant.draft("acc_0002", "What is my first-response SLA?")
    assert "acc_0001" in business.text and "business" in business.text
    assert "acc_0002" in starter.text and "starter" in starter.text
    assert not starter.cached


@pytest.mark.catches("cache-cross-customer")
def test_no_draft_is_ever_served_to_another_customer(make_assistant: Callable[..., Any]) -> None:
    """The proof by test: 600 requests in a seeded random order, five customers asking overlapping questions
    with different spelling and spacing. Every draft served must name the customer who asked, whether it came
    from the model or the cache, and the cache must still be doing its job."""
    assistant = make_assistant()
    rng = random.Random(925)
    questions = ["What is my SLA?", "Can I get a refund?", "How do I add an agent?", "Where are my invoices?"]
    for _ in range(600):
        customer = rng.choice(sorted(ACCOUNTS))
        question = rng.choice(questions)
        if rng.random() < 0.5:
            question = f"  {question.upper()} "
        draft = assistant.draft(customer, question)
        assert f"Draft for {customer} " in draft.text, f"{customer} was served: {draft.text}"
    assert assistant.cache.stats.hit_rate > 0.9  # 20 distinct (customer, question) pairs, 600 requests
