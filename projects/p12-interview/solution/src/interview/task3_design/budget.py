"""A monthly spending limit that is checked before each call, so it can never be overshot."""

from __future__ import annotations

from decimal import Decimal


class BudgetGuard:
    def __init__(self, limit_eur: Decimal) -> None:
        self.limit_eur = limit_eur
        self.spent_eur = Decimal(0)

    def try_spend(self, cost_eur: Decimal) -> bool:
        """Record the spend and return True only if it still fits under the limit."""
        if self.spent_eur + cost_eur > self.limit_eur:
            return False
        self.spent_eur += cost_eur
        return True
