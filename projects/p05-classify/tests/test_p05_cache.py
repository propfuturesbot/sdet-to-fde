"""The exact prompt cache (LRU) and the semantic cache, which never serves one account another's answer."""

from __future__ import annotations

from p05_fakes import PII_TICKET, FakeClient, tag_json
from ticket_ai.cache import CachingClient, SemanticCache
from ticket_ai.pipeline import TicketAI
from ticket_ai.routing import Router

from llmkit import HashingEmbedder, Message, embed

ASK: list[Message] = [{"role": "user", "content": "tag: charged twice"}]
OTHER: list[Message] = [{"role": "user", "content": "tag: locked out"}]


def test_identical_requests_are_answered_once() -> None:
    inner = FakeClient("billing")
    cached = CachingClient(inner)
    assert cached.chat(ASK).text == cached.chat(ASK).text == "billing"
    assert len(inner.seen) == 1 and cached.hits == 1


def test_any_difference_in_the_request_is_a_miss() -> None:
    inner = FakeClient("billing")
    cached = CachingClient(inner)
    cached.chat(ASK)
    cached.chat(ASK, temperature=0.7)
    cached.chat(OTHER)
    assert len(inner.seen) == 3 and cached.hits == 0


def test_the_least_recently_used_answer_is_evicted() -> None:
    inner = FakeClient("x")
    cached = CachingClient(inner, maxsize=2)
    third: list[Message] = [{"role": "user", "content": "tag: refund"}]
    cached.chat(ASK)
    cached.chat(OTHER)
    cached.chat(ASK)  # ASK is now the most recently used
    cached.chat(third)  # evicts OTHER
    cached.chat(ASK)
    cached.chat(OTHER)
    assert cached.hits == 2 and len(inner.seen) == 4


def test_semantic_cache_reuses_an_answer_for_a_near_duplicate() -> None:
    cache: SemanticCache[str] = SemanticCache(HashingEmbedder(), threshold=0.8)
    cache.put("acc_0001", "Our card was charged twice for the Team plan this month.", "billing")
    assert cache.get("acc_0001", "Our card was charged twice for the Team plan this month!") == "billing"
    assert cache.get("acc_0001", "The Slack integration stopped posting new tickets.") is None


def test_semantic_cache_never_crosses_accounts() -> None:
    cache: SemanticCache[str] = SemanticCache(HashingEmbedder(), threshold=0.8)
    text = "Our card was charged twice for the Team plan this month."
    cache.put("acc_0001", text, "billing")
    assert cache.get("acc_0002", text) is None  # the identical text, another customer: no hit


class SpyEmbedder(HashingEmbedder):
    def __init__(self) -> None:
        super().__init__()
        self.texts: list[str] = []

    def embed(self, texts: list[str]) -> list[embed.Vector]:
        self.texts += texts
        return super().embed(texts)


def test_tagging_goes_through_the_cache_with_redacted_text_only() -> None:
    small = FakeClient(tag_json("refund", 0.9), model="qwen3:1.7b")
    embedder = SpyEmbedder()
    ai = TicketAI(Router(small, FakeClient(tag_json()), 0.6), FakeClient("s"), SemanticCache(embedder))
    first, second = ai.tag(PII_TICKET), ai.tag(PII_TICKET)
    other_account = ai.tag(PII_TICKET.model_copy(update={"account_id": "acc_0099"}))
    assert (first.model, second.model, other_account.model) == ("qwen3:1.7b", "cache", "qwen3:1.7b")
    assert second.tag == first.tag and second.calls == ()
    assert len(small.seen) == 2
    assert all("davidwilliams@example.com" not in t and "[EMAIL_1]" in t for t in embedder.texts)
