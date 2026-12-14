"""The canary: a sticky split by customer, and a verdict from the two arms."""

from __future__ import annotations

from helios_ops.canary import Arm, judge


def test_the_split_is_sticky_and_growing_the_slice_only_adds_customers() -> None:
    from helios_ops.canary import in_canary

    customers = [f"acc_{i:04d}" for i in range(1, 1001)]
    at_5 = {c for c in customers if in_canary(c, 5)}
    at_20 = {c for c in customers if in_canary(c, 20)}
    assert at_5 == {c for c in customers if in_canary(c, 5)}  # same answer every time
    assert at_5 < at_20
    assert 30 <= len(at_5) <= 70 and 160 <= len(at_20) <= 240


def arm(requests: int, errors: int = 0, latency: float = 1000.0, down: int = 0, ratings: int = 0) -> Arm:
    a = Arm()
    for i in range(requests):
        a.observe(latency, error=i < errors)
    for i in range(ratings):
        a.rate(thumbs_up=i >= down)
    return a


def test_wait_until_the_canary_has_enough_traffic() -> None:
    assert judge(arm(1000), arm(50, errors=50)).decision == "wait"


def test_promote_when_no_worse() -> None:
    assert judge(arm(1000, errors=5), arm(300, errors=1, latency=1100)).decision == "promote"


def test_roll_back_on_errors_latency_or_thumbs() -> None:
    errors = judge(arm(1000, errors=5), arm(300, errors=12))
    assert errors.decision == "rollback" and "error rate" in errors.reasons[0]
    assert "p95" in judge(arm(1000), arm(300, latency=1500)).reasons[0]
    thumbs = judge(arm(1000, down=5, ratings=100), arm(300, down=12, ratings=40))
    assert thumbs.decision == "rollback" and "thumbs down" in thumbs.reasons[0]
    assert judge(arm(1000, down=5, ratings=100), arm(300, down=5, ratings=10)).decision == "promote"
