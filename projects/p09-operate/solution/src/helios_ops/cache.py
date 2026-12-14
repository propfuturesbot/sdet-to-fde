"""The draft cache: the same question from the same customer is answered once, then served from memory.

**The key is (customer, normalised question).** A draft is written from the question *and the customer's
account* (plan, SLA, refund window), so the question alone does not determine the answer. Keyed on the
question alone, "What is my SLA?" from one account would be served the draft written for another: their plan,
their numbers. That is a data leak, and it is silent: no error, no alert, a plausible answer. The customer is
therefore part of the key's *type*, so no code path can look an answer up without saying whose it is.

**LRU with a TTL.** An `OrderedDict` keeps entries in use order: a hit moves the entry to the end, an insert
past `maxsize` drops the first (least recently used), both O(1). Entries older than `ttl_s` are stale (the
help centre or the account's plan may have changed) and count as misses.

**Measured, not assumed.** Every lookup counts as a hit or a miss, and a hit adds the cost and latency of the
call it saved, so the weekly report can say what the cache is worth.
"""

from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

_SPACE = re.compile(r"\s+")

CacheKey = tuple[str, str]  # (customer, normalised question)


def normalise(question: str) -> str:
    """Case and spacing only: anything looser ("can"/"can't") changes the meaning and belongs in a test."""
    return _SPACE.sub(" ", question.casefold()).strip(" ?!.")


@dataclass(frozen=True)
class Cached:
    text: str
    cost_usd: float
    latency_ms: float
    stored_at: float


@dataclass
class CacheStats:
    hits: int = 0
    misses: int = 0
    saved_usd: float = 0.0
    saved_ms: float = 0.0

    @property
    def lookups(self) -> int:
        return self.hits + self.misses

    @property
    def hit_rate(self) -> float:
        return self.hits / self.lookups if self.lookups else 0.0


class AnswerCache:
    def __init__(
        self, maxsize: int = 10_000, ttl_s: float = 24 * 3600, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.maxsize = maxsize
        self.ttl_s = ttl_s
        self.clock = clock
        self.stats = CacheStats()
        self._entries: OrderedDict[CacheKey, Cached] = OrderedDict()
        self._lock = threading.Lock()  # requests run on a thread pool; held for dict operations only

    @staticmethod
    def key(customer: str, question: str) -> CacheKey:
        return (customer, normalise(question))

    def get(self, customer: str, question: str) -> Cached | None:
        key = self.key(customer, question)
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and self.clock() - entry.stored_at > self.ttl_s:
                del self._entries[key]
                entry = None
            if entry is None:
                self.stats.misses += 1
                return None
            self._entries.move_to_end(key)
            self.stats.hits += 1
            self.stats.saved_usd += entry.cost_usd
            self.stats.saved_ms += entry.latency_ms
            return entry

    def put(self, customer: str, question: str, text: str, cost_usd: float, latency_ms: float) -> None:
        key = self.key(customer, question)
        with self._lock:
            self._entries[key] = Cached(text, cost_usd, latency_ms, self.clock())
            self._entries.move_to_end(key)
            if len(self._entries) > self.maxsize:
                self._entries.popitem(last=False)

    def __len__(self) -> int:
        return len(self._entries)
