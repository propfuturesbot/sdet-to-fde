"""Prices, the ledger per customer and feature, budgets and the routing savings."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

import pytest
from helios_ops.costs import Budget, BudgetExceeded, CostLedger, PriceBook, SpendGuard
from p09_fakes import ScriptedTagger


def test_prices_per_million_tokens_and_unknown_models_fail_loudly() -> None:
    prices = PriceBook()
    assert prices.cost("qwen3:4b", 1_000_000, 0) == 3.0
    assert prices.cost("qwen3:1.7b", 0, 1_000_000) == 0.6
    with pytest.raises(KeyError, match="no price"):
        prices.cost("mystery-model", 10, 10)


def test_ledger_totals_by_customer_and_feature_and_top_spenders() -> None:
    ledger = CostLedger()
    for customer, feature, usd in [
        ("a", "tag", 1.0),
        ("a", "draft", 2.0),
        ("b", "draft", 0.5),
        ("c", "tag", 4.0),
    ]:
        ledger.record(customer, feature, usd)
    assert ledger.spent("a") == 3.0 and ledger.spent("nobody") == 0.0
    assert ledger.by_feature() == {"tag": 5.0, "draft": 2.5}
    assert ledger.top_customers(2) == [("c", 4.0), ("a", 3.0)]
    assert ledger.total == 7.5


def test_a_call_that_does_not_fit_the_budget_is_refused_before_it_is_made() -> None:
    ledger = CostLedger()
    ledger.record("acc_0001", "draft", 9.95)
    guard = SpendGuard(ledger, {"acc_0001": Budget(10.0)})
    with pytest.raises(BudgetExceeded, match="9.95 of a \\$10.00"), guard.spend("acc_0001", "draft", 0.10):
        pytest.fail("the call must not run")
    with guard.spend("acc_0002", "draft", 1_000.0):  # no budget and no default: unlimited
        pass
    assert guard.usage("acc_0001") == pytest.approx(0.995)


@pytest.mark.catches("latency-collapse")
def test_reservations_stop_two_concurrent_calls_from_both_passing_the_check() -> None:
    """While one call is in flight, a second customer call is checked at once (not after the first call), and
    refused, because the first call's worst case is still reserved."""
    guard = SpendGuard(CostLedger(), {}, default=Budget(1.0))
    outcome: list[str] = []

    def second_call() -> None:
        try:
            guard.check("acc_0001", 0.6)
            outcome.append("allowed")
        except BudgetExceeded:
            outcome.append("refused")

    with guard.spend("acc_0001", "draft", 0.6) as first:
        checker = threading.Thread(target=second_call, daemon=True)
        checker.start()
        checker.join(timeout=2)
        assert outcome == ["refused"]
        first.cost_usd = 0.2
    guard.check("acc_0001", 0.6)  # settled at the real $0.20: there is room again
    assert guard.ledger.spent("acc_0001") == 0.2


def test_over_budget_customers_get_no_model_call(make_assistant: Callable[..., Any]) -> None:
    ledger = CostLedger()
    ledger.record("acc_0002", "draft", 5.0)
    assistant = make_assistant(guard=SpendGuard(ledger, {"acc_0002": Budget(5.0)}))
    with pytest.raises(BudgetExceeded):
        assistant.draft("acc_0002", "Can I get a refund?")
    assert assistant.drafter.seen == []
    assistant.draft("acc_0001", "Can I get a refund?")  # another customer is unaffected


def test_routing_counts_escalations_and_what_the_small_model_saved(
    make_assistant: Callable[..., Any],
) -> None:
    unsure = make_assistant(small=ScriptedTagger("qwen3:1.7b", "login", 0.5))
    unsure.tag("acc_0001", "Locked out", "Three attempts and locked.")
    assert (unsure.routing.tagged, unsure.routing.escalated, unsure.routing.savings_usd) == (1, 1, 0.0)

    sure = make_assistant()
    tagged = sure.tag("acc_0001", "Locked out", "Three attempts and locked.")
    assert (tagged.model, tagged.escalated) == ("qwen3:1.7b", False)
    small_cost = (600 * 0.15 + 300 * 0.60) / 1e6
    at_strong_prices = (600 * 3.0 + 300 * 15.0) / 1e6
    assert tagged.cost_usd == pytest.approx(small_cost)
    assert sure.routing.savings_usd == pytest.approx(at_strong_prices - small_cost)
    assert sure.routing.small_share == 1.0


def test_an_invalid_small_answer_escalates(make_assistant: Callable[..., Any]) -> None:
    assistant = make_assistant(small=ScriptedTagger("qwen3:1.7b", "", 0, text='{"label": "other"}'))
    assert assistant.tag("acc_0001", "SSO", "Okta loops").label == "sso"
