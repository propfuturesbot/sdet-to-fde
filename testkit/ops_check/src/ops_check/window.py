"""A sliding time window over a stream of (time, value) events: count, sum, mean and percentiles of the last
`span_s` seconds.

Two structures, each for what it is good at:
- a `deque` in arrival order. New events go on the right, expired ones leave on the left. Each event is
  appended once and popped once, so expiry is amortised O(1) per event, and the running sum and count make
  `count`, `sum` and `mean` O(1).
- a sorted list of the same values for percentiles. `bisect.insort` finds the place in O(log n) but shifts the
  list, so an insert or a removal is O(n); a percentile is then O(1) (nearest rank). A heap cannot do this: it
  gives the minimum, not the 95th percentile, and cannot drop an arbitrary expired value cheaply.

For a few thousand events per window (a five-minute window at tens of requests per second) the O(n) shift is
a memmove of a few kilobytes. Past that, keep a fixed-bucket histogram per window (what Prometheus does):
O(1) per event, percentiles approximate to a bucket.
"""

from __future__ import annotations

import bisect
from collections import deque


class SlidingWindow:
    def __init__(self, span_s: float) -> None:
        if span_s <= 0:
            raise ValueError("span_s must be positive")
        self.span_s = span_s
        self._events: deque[tuple[float, float]] = deque()
        self._sorted: list[float] = []
        self._sum = 0.0

    def add(self, t: float, value: float) -> None:
        """Events must arrive in time order (one process, one clock); an older event would never expire."""
        if self._events and t < self._events[-1][0]:
            raise ValueError(f"event at {t} is older than the last one at {self._events[-1][0]}")
        self._events.append((t, value))
        bisect.insort(self._sorted, value)
        self._sum += value
        self.expire(t)

    def expire(self, now: float) -> None:
        """Drop events at or before `now - span_s`: the window is (now - span_s, now]."""
        cutoff = now - self.span_s
        while self._events and self._events[0][0] <= cutoff:
            _, value = self._events.popleft()
            del self._sorted[bisect.bisect_left(self._sorted, value)]
            self._sum -= value

    @property
    def count(self) -> int:
        return len(self._events)

    @property
    def sum(self) -> float:
        return self._sum

    @property
    def mean(self) -> float:
        return self._sum / len(self._events) if self._events else 0.0

    def percentile(self, pct: float) -> float:
        """Nearest rank: the smallest value with at least pct% of the values at or below it."""
        if not self._sorted:
            return 0.0
        rank = max(1, -(-pct * len(self._sorted) // 100))  # ceil without floats drifting
        return self._sorted[int(rank) - 1]
