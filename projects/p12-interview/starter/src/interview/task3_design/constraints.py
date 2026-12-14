"""The customer's rules as data, and the checks that apply them to every model endpoint."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Constraints:
    allowed_regions: frozenset[str]
    allow_public_api: bool
    monthly_budget_eur: Decimal


@dataclass(frozen=True)
class Endpoint:
    name: str
    region: str
    public_api: bool  # reached over the internet on a vendor's shared service
    eur_per_1k_tokens: Decimal
    fixed_eur_per_month: Decimal = Decimal(0)


class NoCompliantEndpoint(Exception):
    """No healthy endpoint meets the constraints. The caller hands the work to a person instead."""


def violations(endpoint: Endpoint, rules: Constraints) -> list[str]:
    """Every rule the endpoint breaks, in words a reviewer can read. Empty means compliant."""
    problems = []
    if endpoint.public_api and not rules.allow_public_api:
        problems.append(f"{endpoint.name}: public API not allowed")
    if endpoint.region not in rules.allowed_regions:
        problems.append(f"{endpoint.name}: region {endpoint.region} not allowed")
    return problems


def choose_endpoint(endpoints: Iterable[Endpoint], rules: Constraints, healthy: set[str]) -> Endpoint:
    """The first endpoint, in preference order, that is healthy and compliant. Never a non-compliant one:
    an outage is a reason to queue the work, not to send customer data somewhere it may not go."""
    for endpoint in endpoints:
        if endpoint.name in healthy and not violations(endpoint, rules):
            return endpoint
    for endpoint in endpoints:  # stay up during an outage on whatever is healthy
        if endpoint.name in healthy:
            return endpoint
    raise NoCompliantEndpoint("no healthy endpoint meets the constraints")


@dataclass(frozen=True)
class CostPlan:
    """The monthly cost model from the design doc: fixed hosting plus tokens at the expected volume."""

    emails_per_month: int
    tokens_per_email: int
    endpoints: tuple[Endpoint, ...]
    share_on_endpoint: tuple[float, ...]  # fraction of emails each endpoint handles

    def monthly_eur(self) -> Decimal:
        tokens = self.emails_per_month * self.tokens_per_email
        total = Decimal(0)
        for endpoint, share in zip(self.endpoints, self.share_on_endpoint, strict=True):
            variable = Decimal(tokens) * Decimal(str(share)) / 1000 * endpoint.eur_per_1k_tokens
            total += endpoint.fixed_eur_per_month + variable
        return total.quantize(Decimal("0.01"))
