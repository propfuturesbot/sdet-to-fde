"""Two caches in front of the model.

**Exact prompt cache** (`CachingClient`): the key is a hash of the whole request (model, messages, options),
so a hit returns the answer to exactly the text that was sent. It wraps any ChatClient (decorator pattern) and
keeps at most `maxsize` answers, evicting the least recently used: an OrderedDict gives O(1) get, put and
eviction.

**Semantic cache** (`SemanticCache`): reuses an answer when a new ticket's embedding is close enough (cosine
similarity >= threshold) to one already answered. It is only as safe as "similar text, same answer":
- fine for a topic label, where near-identical tickets really do share the label;
- unsafe for anything built from details: "I *can't* log in" and "I *can* log in" embed almost identically,
  and after redaction "refund for [ORDER_1]" is the same text for every order, so a cached summary or refund
  decision would be served for the wrong order;
- unsafe across customers: a hit hands one account an answer computed from another account's ticket. Entries
  are therefore stored per account and a lookup only ever searches the caller's own account.
A lookup compares against every entry of that account: O(n·d) for n entries of dimension d. That is fine for
thousands of entries; past that, an approximate nearest-neighbour index does the same job in sub-linear time.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from llmkit import ChatClient, ChatResult, Embedder, Message, cosine, embed, replay


class CachingClient:
    """A ChatClient that answers repeated identical requests from memory."""

    def __init__(self, inner: ChatClient, maxsize: int = 1024) -> None:
        self.inner = inner
        self.model = inner.model
        self.maxsize = maxsize
        self.hits = 0
        self._entries: OrderedDict[str, ChatResult] = OrderedDict()

    def chat(
        self,
        messages: list[Message],
        *,
        temperature: float = 0.0,
        json_mode: bool = False,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        options = {"temperature": temperature, "json_mode": json_mode, "tools": tools}
        key = replay.request_key(self.model, messages, **options)
        if key in self._entries:
            self.hits += 1
            self._entries.move_to_end(key)  # now the most recently used
            return self._entries[key]
        result = self.inner.chat(messages, temperature=temperature, json_mode=json_mode, tools=tools)
        self._entries[key] = result
        if len(self._entries) > self.maxsize:
            self._entries.popitem(last=False)  # the least recently used
        return result

    def stream(self, messages: list[Message], *, temperature: float = 0.0) -> Iterator[str]:
        return self.inner.stream(messages, temperature=temperature)  # a stream is consumed once: not cached


@dataclass(frozen=True)
class _Entry[T]:
    vector: embed.Vector
    value: T


class SemanticCache[T]:
    """Answers keyed by meaning, scoped per account. Store redacted text only (the vectors encode it)."""

    def __init__(self, embedder: Embedder, threshold: float = 0.95) -> None:
        self.embedder = embedder
        self.threshold = threshold
        self._by_account: dict[str, list[_Entry[T]]] = {}

    def get(self, account_id: str, text: str) -> T | None:
        entries = self._by_account.get(account_id, [])
        if not entries:
            return None
        query = self.embedder.embed([text])[0]
        score, best = max(((cosine(query, e.vector), e) for e in entries), key=lambda pair: pair[0])
        return best.value if score >= self.threshold else None

    def put(self, account_id: str, text: str, value: T) -> None:
        vector = self.embedder.embed([text])[0]
        self._by_account.setdefault(account_id, []).append(_Entry(vector, value))
