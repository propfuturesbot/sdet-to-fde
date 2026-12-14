"""The configuration the design doc proposes for the customer. Tests check it against the constraints, so the
doc's numbers cannot drift away from the rules without a red build."""

from __future__ import annotations

from decimal import Decimal

from interview.task3_design.constraints import Constraints, CostPlan, Endpoint

CUSTOMER_RULES = Constraints(
    allowed_regions=frozenset({"eu-central", "eu-west"}),
    allow_public_api=False,
    monthly_budget_eur=Decimal(3000),
)

# Preference order: the self-hosted model first, the in-region private deployment as the overflow.
ENDPOINTS = (
    Endpoint("self-hosted-8b", "eu-central", False, Decimal("0"), fixed_eur_per_month=Decimal(1450)),
    Endpoint("private-deployment-eu", "eu-west", False, Decimal("0.006")),
)

PLAN = CostPlan(
    emails_per_month=30_000,
    tokens_per_email=3_000,
    endpoints=ENDPOINTS,
    share_on_endpoint=(0.8, 0.2),
)

# What is left for tokens after fixed hosting, with a 20% margin kept back for growth.
VARIABLE_BUDGET_EUR = (
    (CUSTOMER_RULES.monthly_budget_eur - sum(e.fixed_eur_per_month for e in ENDPOINTS)) * Decimal("0.8")
).quantize(Decimal("0.01"))
