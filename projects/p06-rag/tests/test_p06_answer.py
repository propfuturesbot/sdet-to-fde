"""Generation on its own: the prompt, citations, refusals and conflicting documents."""

from __future__ import annotations

from datetime import date

import pytest
from helios_rag.answer import REFUSAL, answer_question, build_messages, order_sources, parse_citations
from helios_rag.chunk import Chunk
from helios_rag.index import Scored
from helios_rag.retrieve import Retrieval

MIN_SIMILARITY = 0.62


def chunk(slug: str, text: str, updated: date, category: str = "Refunds and cancellations") -> Chunk:
    return Chunk(
        f"{slug}#0",
        slug,
        slug.replace("-", " ").title(),
        category,
        1,
        updated,
        f"/help/{slug}",
        "",
        "public",
        text,
    )


OLD = chunk("cancel-and-get-refund", "Refund within 14 days.", date(2025, 1, 20))
NEW = chunk("refund-policy", "Refund within 30 days.", date(2026, 3, 1))
RATE = chunk("api-rate-limits", "120 requests per minute.", date(2026, 2, 1), "Integrations and API")


def retrieval(*chunks: Chunk, best: float = 0.8) -> Retrieval:
    return Retrieval([Scored(c, 0.1) for c in chunks], best)


def test_p06_parse_citations_keeps_valid_numbers_in_order() -> None:
    assert parse_citations("A [2]. B [1][3]. C [1, 2]. D [9].", n_sources=3) == [2, 1, 3]


def test_p06_prompt_numbers_every_source_and_asks_for_citations() -> None:
    system, user = build_messages("How fast?", [RATE])
    assert "[1]" in system["content"]
    assert user["content"].startswith("Sources:\n\n[1] Api Rate Limits")
    assert user["content"].endswith("120 requests per minute.\n\nQuestion: How fast?")


def test_p06_a_cited_answer_is_returned_with_its_sources(fake_chat) -> None:
    fake_chat.reply = "120 requests per minute [1]."
    answer = answer_question("Rate limit?", retrieval(RATE), fake_chat, MIN_SIMILARITY)
    assert (answer.text, answer.refused) == ("120 requests per minute [1].", False)
    assert [c.doc_slug for _, c in answer.cited_sources] == ["api-rate-limits"]


@pytest.mark.catches("unsupported-answer")
def test_p06_weak_retrieval_refuses_without_asking_the_model(fake_chat) -> None:
    answer = answer_question("Weather?", retrieval(RATE, best=0.5), fake_chat, MIN_SIMILARITY)
    assert (answer.text, answer.refused) == (REFUSAL, True)
    assert fake_chat.calls == []


@pytest.mark.catches("unsupported-answer")
def test_p06_an_answer_that_cites_nothing_is_refused(fake_chat) -> None:
    fake_chat.reply = "Helios offers a 50% discount to non-profits."
    answer = answer_question("Non-profit discount?", retrieval(RATE), fake_chat, MIN_SIMILARITY)
    assert answer.refused
    assert "50%" not in answer.text


@pytest.mark.catches("unsupported-answer")
def test_p06_the_model_saying_it_does_not_know_is_a_refusal(fake_chat) -> None:
    fake_chat.reply = "I don't know"
    answer = answer_question("Self-hosting?", retrieval(RATE), fake_chat, MIN_SIMILARITY)
    assert (answer.text, answer.refused, answer.sources) == (REFUSAL, True, [])


@pytest.mark.catches("stale-doc-wins")
def test_p06_the_newest_document_is_listed_first() -> None:
    assert order_sources([OLD, RATE, NEW]) == [NEW, RATE, OLD]


@pytest.mark.catches("stale-doc-wins")
def test_p06_the_prompt_shows_dates_and_flags_the_older_document(fake_chat) -> None:
    answer_question("Refund window?", retrieval(OLD, NEW), fake_chat, MIN_SIMILARITY)
    user = fake_chat.calls[0][1]["content"]
    assert "[1] Refund Policy (updated 2026-03-01, version 1)" in user
    assert "[2] Cancel And Get Refund (updated 2025-01-20, version 1) OLDER than [1]" in user
    assert "newer one is correct" in fake_chat.calls[0][0]["content"]


def test_p06_documents_on_other_topics_are_not_flagged_as_older(fake_chat) -> None:
    answer_question("Rate limit?", retrieval(NEW, RATE), fake_chat, MIN_SIMILARITY)
    assert "OLDER" not in fake_chat.calls[0][1]["content"]
