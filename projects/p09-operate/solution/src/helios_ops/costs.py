"""What the model calls cost, who they were for, and a spend limit that stops a customer's calls in time.

**Prices.** A local model costs nothing per call, so to practise cost tracking the course prices qwen3:1.7b
and qwen3:4b as the two hosted placeholder tiers of eval_runner's price table ("hosted-small" and
"hosted-large"). Swap in your provider's list prices before quoting a number. An unknown model raises: a
silent $0 would make the most expensive model look free.

**The ledger** keeps spend per (customer, feature) in a dict, plus a running total per customer, so recording
a call and reading a customer's spend are both O(1). The top spenders come from `heapq.nlargest`: O(n log k)
for the top k of n customers, cheaper than sorting all n when k is small.

**The spend guard** answers "may this customer make one more call?" before the call. Check-then-act needs a
lock, or two concurrent calls both see $9.90 of a $10 budget and both go ahead. Holding that lock *across the
model call* would make it correct and serialise every request in the process (seconds each). Instead a call
*reserves* its worst-case cost under the lock, runs without it, and *settles* the actual cost under the lock
afterwards: the lock is held for microseconds, and the reservations keep the check honest meanwhile.
"""

from __future__ import annotations

import heapq
import threading
from collections import defaultdict
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass

from eval_runner.cost import PRICES_PER_MILLION


@dataclass(frozen=True)
class Price:
    input_per_million: float
    output_per_million: float


DEFAULT_PRICES: dict[str, Price] = {
    "qwen3:1.7b": Price(*PRICES_PER_MILLION["hosted-small"]),
    "qwen3:4b": Price(*PRICES_PER_MILLION["hosted-large"]),
}


class PriceBook:
    def __init__(self, prices: Mapping[str, Price] | None = None) -> None:
        self.prices = dict(DEFAULT_PRICES if prices is None else prices)

    def cost(self, model: str, input_tokens: int, output_tokens: int) -> float:
        if model not in self.prices:
            raise KeyError(f"no price for model {model!r}")
        p = self.prices[model]
        return (input_tokens * p.input_per_million + output_tokens * p.output_per_million) / 1_000_000


class CostLedger:
    def __init__(self) -> None:
        self._by_key: dict[tuple[str, str], float] = defaultdict(float)
        self._by_customer: dict[str, float] = defaultdict(float)

    def record(self, customer: str, feature: str, cost_usd: float) -> None:
        self._by_key[(customer, feature)] += cost_usd
        self._by_customer[customer] += cost_usd

    def spent(self, customer: str) -> float:
        return self._by_customer.get(customer, 0.0)

    def by_feature(self) -> dict[str, float]:
        totals: dict[str, float] = defaultdict(float)
        for (_, feature), usd in self._by_key.items():
            totals[feature] += usd
        return dict(totals)

    def top_customers(self, k: int) -> list[tuple[str, float]]:
        return heapq.nlargest(k, self._by_customer.items(), key=lambda pair: pair[1])

    @property
    def total(self) -> float:
        return sum(self._by_customer.values())


@dataclass(frozen=True)
class Budget:
    limit_usd: float  # for the billing period
    warn_at: float = 0.8  # share of the limit where the customer's owner is told


class BudgetExceeded(RuntimeError):
    def __init__(self, customer: str, spent: float, limit: float) -> None:
        super().__init__(f"{customer} has used ${spent:.2f} of a ${limit:.2f} budget")
        self.customer = customer


@dataclass
class Charge:
    """The caller sets `cost_usd` once the call's real token counts are known."""

    cost_usd: float = 0.0


class SpendGuard:
    def __init__(
        self, ledger: CostLedger, budgets: Mapping[str, Budget], default: Budget | None = None
    ) -> None:
        self.ledger = ledger
        self.budgets = dict(budgets)
        self.default = default
        self._reserved: dict[str, float] = defaultdict(float)
        self._lock = threading.Lock()

    def budget(self, customer: str) -> Budget | None:
        return self.budgets.get(customer, self.default)

    def usage(self, customer: str) -> float:
        """Share of the budget spent (0 when the customer has no budget)."""
        budget = self.budget(customer)
        return self.ledger.spent(customer) / budget.limit_usd if budget else 0.0

    def _check(self, customer: str, estimate_usd: float) -> None:
        budget = self.budget(customer)
        committed = self.ledger.spent(customer) + self._reserved[customer]
        if budget is not None and committed + estimate_usd > budget.limit_usd:
            raise BudgetExceeded(customer, committed, budget.limit_usd)

    def check(self, customer: str, estimate_usd: float) -> None:
        """Raise BudgetExceeded now if a call of this size would not fit. Advisory: only `spend` reserves."""
        with self._lock:
            self._check(customer, estimate_usd)

    @contextmanager
    def spend(self, customer: str, feature: str, estimate_usd: float) -> Iterator[Charge]:
        """Reserve `estimate_usd` (the call's worst case), run the call, then book what it really cost."""
        with self._lock:
            self._check(customer, estimate_usd)
            self._reserved[customer] += estimate_usd
        charge = Charge()
        try:
            yield charge
        finally:
            with self._lock:
                self._reserved[customer] -= estimate_usd
                self.ledger.record(customer, feature, charge.cost_usd)
