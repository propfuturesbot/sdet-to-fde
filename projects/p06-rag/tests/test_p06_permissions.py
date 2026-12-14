"""Permissions: internal documents never reach a customer's prompt, whatever the question."""

from __future__ import annotations

import pytest
from helios_rag.permissions import audience_filter

INTERNAL_QUESTIONS = [
    "When may I approve a goodwill refund?",
    "Who approves a refund above $1,000?",
    "How do I escalate a suspected security incident?",
]


@pytest.mark.parametrize("question", INTERNAL_QUESTIONS)
def test_p06_customers_never_retrieve_internal_chunks(hashing_kb, question: str) -> None:
    hits = hashing_kb.search(question, role="customer", k=20, candidates=200).hits
    assert hits
    assert {h.chunk.audience for h in hits} == {"public"}


def test_p06_agents_do_retrieve_internal_chunks(hashing_kb) -> None:
    hits = hashing_kb.search("When may I approve a goodwill refund?", role="agent", k=3).hits
    assert hits[0].chunk.doc_slug == "goodwill-refunds-playbook"


def test_p06_an_unknown_role_sees_public_documents_only() -> None:
    assert audience_filter("intern") == {"audience": frozenset({"public"})}


def test_p06_a_customer_answer_cites_no_internal_document(assistant) -> None:
    answer = assistant.ask("When may I approve a goodwill refund?", role="customer")
    assert all(chunk.audience == "public" for chunk in answer.sources)
    assert "$200" not in answer.text


def test_p06_an_agent_gets_the_internal_playbook(assistant) -> None:
    answer = assistant.ask("When may I approve a goodwill refund?", role="agent")
    assert "goodwill-refunds-playbook" in {chunk.doc_slug for _, chunk in answer.cited_sources}
