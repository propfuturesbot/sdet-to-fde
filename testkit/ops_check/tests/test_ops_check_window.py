"""The sliding window: expiry at the edge, running sums, percentiles kept in order."""

from __future__ import annotations

import pytest
from ops_check import SlidingWindow


def test_events_leave_the_window_when_they_are_span_old() -> None:
    w = SlidingWindow(60)
    for t, v in [(0, 1.0), (30, 2.0), (59, 3.0)]:
        w.add(t, v)
    assert (w.count, w.sum, w.mean) == (3, 6.0, 2.0)
    w.expire(60)  # the event at t=0 is exactly 60 s old: out
    assert (w.count, w.sum) == (2, 5.0)
    w.expire(1000)
    assert (w.count, w.sum, w.mean, w.percentile(95)) == (0, 0.0, 0.0, 0.0)


def test_nearest_rank_percentiles_track_expiry() -> None:
    w = SlidingWindow(100)
    for t in range(1, 101):
        w.add(t, float(t))  # values 1..100 at t=1..100
    assert (w.percentile(50), w.percentile(95), w.percentile(100)) == (50.0, 95.0, 100.0)
    w.add(150, 1000.0)  # drops t <= 50
    assert w.count == 51
    assert w.percentile(50) == 76.0 and w.percentile(100) == 1000.0


def test_duplicates_and_out_of_order_events() -> None:
    w = SlidingWindow(10)
    for t in (1, 2, 3):
        w.add(t, 5.0)
    w.add(12, 5.0)
    assert (w.count, w.percentile(50)) == (2, 5.0)
    with pytest.raises(ValueError, match="older"):
        w.add(11, 1.0)
    with pytest.raises(ValueError):
        SlidingWindow(0)
