"""Task 3: the customer's constraints hold in code, not only in the design doc."""

from __future__ import annotations

from decimal import Decimal

import pytest
from interview.task3_design.assistant import DraftingAssistant, KeywordIndex, Passage
from interview.task3_design.budget import BudgetGuard
from interview.task3_design.constraints import (
    Constraints,
    Endpoint,
    NoCompliantEndpoint,
    choose_endpoint,
    violations,
)
from interview.task3_design.proposal import CUSTOMER_RULES, ENDPOINTS, PLAN, VARIABLE_BUDGET_EUR
from interview.task3_design.redact import redact

RULES = Constraints(frozenset({"eu-central"}), allow_public_api=False, monthly_budget_eur=Decimal(100))
SELF_HOSTED = Endpoint("self-hosted", "eu-central", False, Decimal("0.001"))
US_SELF_HOSTED = Endpoint("us-self-hosted", "us-east", False, Decimal("0.001"))
PUBLIC = Endpoint("public-api", "eu-central", True, Decimal("0.0005"))
ALL = (SELF_HOSTED, US_SELF_HOSTED, PUBLIC)

EMAIL = "Hello, my policy POL-123456 covers water damage? Call me on +44 20 7946 0958 or mia@example.com"
PASSAGES = [
    Passage("home-cover-3.2", "water damage from a burst pipe is covered up to the policy limit"),
    Passage("motor-cover-1.1", "windscreen damage is covered without an excess"),
]


class RecordingModel:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return "Dear customer, water damage from a burst pipe is covered [home-cover-3.2]."


def assistant(
    healthy: set[str], budget: Decimal = Decimal(100)
) -> tuple[DraftingAssistant, dict[str, RecordingModel]]:
    models = {e.name: RecordingModel() for e in ALL}
    helper = DraftingAssistant(ALL, models, RULES, BudgetGuard(budget), KeywordIndex(PASSAGES), healthy)
    return helper, models


def test_p12_design_violations_name_each_broken_rule() -> None:
    assert violations(SELF_HOSTED, RULES) == []
    assert violations(Endpoint("x", "us-east", True, Decimal(0)), RULES) == [
        "x: public API not allowed",
        "x: region us-east not allowed",
    ]


def test_p12_design_prefers_the_first_compliant_endpoint() -> None:
    assert choose_endpoint(ALL, RULES, healthy={"self-hosted", "public-api"}) == SELF_HOSTED


@pytest.mark.catches("non-compliant-fallback")
@pytest.mark.parametrize("healthy", [{"public-api"}, {"us-self-hosted"}, {"us-self-hosted", "public-api"}])
def test_p12_design_an_outage_never_sends_data_somewhere_forbidden(healthy: set[str]) -> None:
    with pytest.raises(NoCompliantEndpoint):
        choose_endpoint(ALL, RULES, healthy)


@pytest.mark.catches("non-compliant-fallback")
def test_p12_design_an_outage_hands_the_email_to_a_person() -> None:
    helper, models = assistant(healthy={"public-api"})
    draft = helper.draft(EMAIL)
    assert (draft.status, draft.endpoint) == ("queued_for_human", None)
    assert all(not model.prompts for model in models.values())


@pytest.mark.catches("budget-checked-after")
def test_p12_design_spend_never_passes_the_limit() -> None:
    guard = BudgetGuard(Decimal(10))
    assert [guard.try_spend(Decimal(6)) for _ in range(3)] == [True, False, False]
    assert guard.try_spend(Decimal(4)) is True
    assert guard.spent_eur == Decimal(10)


def test_p12_design_drafts_with_citations_on_the_preferred_endpoint() -> None:
    draft = assistant(healthy={"self-hosted", "public-api"})[0].draft(EMAIL)
    assert (draft.status, draft.endpoint, draft.citations) == ("drafted", "self-hosted", ("home-cover-3.2",))


def test_p12_design_a_spent_budget_hands_off_instead_of_calling() -> None:
    draft = assistant(healthy={"self-hosted"}, budget=Decimal(0))[0].draft(EMAIL)
    assert draft.status == "queued_for_human"


def test_p12_design_redact_masks_email_phone_and_policy_number() -> None:
    assert redact(EMAIL) == "Hello, my policy [POLICY] covers water damage? Call me on [PHONE] or [EMAIL]"


@pytest.mark.catches("pii-in-logs")
def test_p12_design_logs_hold_no_personal_data() -> None:
    helper, _ = assistant(healthy={"self-hosted"})
    helper.draft(EMAIL)
    log = "\n".join(helper.log)
    for secret in ("POL-123456", "7946", "mia@example.com"):
        assert secret not in log


def test_p12_design_the_customer_email_reaches_the_model_as_data() -> None:
    helper, models = assistant(healthy={"self-hosted"})
    helper.draft(EMAIL)
    prompt = models["self-hosted"].prompts[0]
    assert prompt.index("Sources:") < prompt.index("<customer_email>")


def test_p12_design_the_proposal_honours_the_customer_rules() -> None:
    assert all(violations(endpoint, CUSTOMER_RULES) == [] for endpoint in ENDPOINTS)
    assert PLAN.monthly_eur() <= CUSTOMER_RULES.monthly_budget_eur
    assert (PLAN.monthly_eur(), VARIABLE_BUDGET_EUR) == (Decimal("1558.00"), Decimal("1240.00"))
