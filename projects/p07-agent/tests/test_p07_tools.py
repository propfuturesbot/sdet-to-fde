"""Each tool on its own, against the seeded Helios in-process: scoping, policy, errors the model can use."""

from __future__ import annotations

import httpx
import pytest
from refund_agent.tools import TOOLS, DryRunGateway, HeliosGateway, ToolError, parse_arguments

ERIN, ERIN_ORDER = "erin62@example.org", "ord_100303"  # 5 Starter seats, USD 75, ordered yesterday
TORRES, OLD_ORDER = "torrescharles@example.org", "ord_100001"  # ordered in August: outside the window
OTHER_ORDER = "ord_100893"  # belongs to linrichard@example.com
REFUNDED_ORDER = "ord_100040"  # lwilliams@example.net, already refunded


def test_p07_every_tool_has_a_schema_the_model_can_read() -> None:
    for spec in TOOLS.values():
        schema = spec.schema()["function"]
        assert schema["description"]
        assert schema["parameters"]["type"] == "object"
        assert schema["parameters"]["additionalProperties"] is False  # unknown arguments are an error


def test_p07_find_orders_lists_the_customers_orders(sandbox, make_toolbox) -> None:
    result = make_toolbox(sandbox, ERIN).call("find_orders", {"customer_email": "Erin62@Example.org"})
    assert [o["order_id"] for o in result["orders"]] == [ERIN_ORDER]
    assert "customer_email" not in result["orders"][0]  # the model sees only what it needs


def test_p07_find_orders_refuses_another_customer(sandbox, make_toolbox) -> None:
    with pytest.raises(ToolError, match="only look up orders of the customer you are helping"):
        make_toolbox(sandbox, ERIN).call("find_orders", {"customer_email": "linrichard@example.com"})


def test_p07_get_order_shows_the_refundable_balance_and_age(sandbox, make_toolbox) -> None:
    order = make_toolbox(sandbox, ERIN).call("get_order", {"order_id": ERIN_ORDER})
    assert order["refundable_cents"] == 7500
    assert order["days_since_order"] == 0
    assert order["items"] == ["5 x Starter seat at 1500 cents"]


@pytest.mark.catches("wrong-order-id")
def test_p07_get_order_hides_another_customers_order(sandbox, make_toolbox) -> None:
    with pytest.raises(ToolError, match=f"No order {OTHER_ORDER} was found for {ERIN}"):
        make_toolbox(sandbox, ERIN).call("get_order", {"order_id": OTHER_ORDER})


def test_p07_bad_arguments_come_back_as_a_usable_error(sandbox, make_toolbox) -> None:
    tools = make_toolbox(sandbox, ERIN)
    with pytest.raises(ToolError, match="order_id: String should match pattern"):
        tools.call("get_order", {"order_id": "100303"})
    with pytest.raises(ToolError, match="amount_cents: Input should be greater than 0"):
        tools.call("propose_refund", {"order_id": ERIN_ORDER, "amount_cents": -5, "reason": "test"})
    with pytest.raises(ToolError, match="There is no tool named refund_everything"):
        tools.call("refund_everything", {})
    with pytest.raises(ToolError, match="not valid JSON"):
        parse_arguments("{order_id: ord_100303")


def test_p07_propose_refund_creates_a_pending_proposal_and_moves_no_money(
    sandbox, make_toolbox, proposals, helios_refunds
) -> None:
    result = make_toolbox(sandbox, ERIN).call(
        "propose_refund", {"order_id": ERIN_ORDER, "amount_cents": 3000, "reason": "Two seats unused"}
    )
    assert result["proposal_id"] == "prop_0001"
    assert result["status"] == "pending"
    assert [p.status for p in proposals.list()] == ["pending"]
    assert helios_refunds(ERIN_ORDER) == [] and sandbox.actions == []


@pytest.mark.parametrize(
    ("customer", "order_id", "amount", "why"),
    [
        (TORRES, OLD_ORDER, 1000, "days old; refunds are only possible within 30 days"),
        (ERIN, ERIN_ORDER, 7501, "At most 7500 cents can be refunded"),
        ("lwilliams@example.net", REFUNDED_ORDER, 100, "has nothing left to refund"),
    ],
)
def test_p07_propose_refund_applies_the_policy_in_code(
    sandbox, make_toolbox, proposals, customer, order_id, amount, why
) -> None:
    with pytest.raises(ToolError, match=why):
        make_toolbox(sandbox, customer).call(
            "propose_refund", {"order_id": order_id, "amount_cents": amount, "reason": "Customer asked"}
        )
    assert proposals.list() == []


@pytest.mark.catches("wrong-order-id")
def test_p07_propose_refund_refuses_an_order_of_another_customer(sandbox, make_toolbox, proposals) -> None:
    """A valid order id, a real order, within policy: only the owner check stands between it and a refund."""
    with pytest.raises(ToolError, match=f"No order {OTHER_ORDER} was found for {ERIN}"):
        make_toolbox(sandbox, ERIN).call(
            "propose_refund", {"order_id": OTHER_ORDER, "amount_cents": 104500, "reason": "Onboarding missed"}
        )
    assert proposals.list() == []


def test_p07_one_open_proposal_per_order(sandbox, make_toolbox) -> None:
    tools = make_toolbox(sandbox, ERIN)
    arguments = {"order_id": ERIN_ORDER, "amount_cents": 1500, "reason": "One seat unused"}
    tools.call("propose_refund", arguments)
    with pytest.raises(ToolError, match="already has an open refund proposal"):
        tools.call("propose_refund", arguments)


def test_p07_issue_refund_needs_an_approved_proposal(sandbox, make_toolbox) -> None:
    tools = make_toolbox(sandbox, ERIN)
    tools.call("propose_refund", {"order_id": ERIN_ORDER, "amount_cents": 1500, "reason": "One seat unused"})
    with pytest.raises(ToolError, match="prop_0001 is pending; only a person can approve a refund"):
        tools.call("issue_refund", {"proposal_id": "prop_0001"})
    assert sandbox.actions == []


def test_p07_the_dry_run_gateway_records_and_never_sends(gateway, helios_refunds) -> None:
    dry = DryRunGateway(gateway)
    made = dry.create_refund(ERIN_ORDER, 1500, "test", "key-1")
    assert made["id"] == "dryrun_1"
    assert dry.actions == [
        {
            "action": "create_refund",
            "order_id": ERIN_ORDER,
            "amount_cents": 1500,
            "reason": "test",
            "idempotency_key": "key-1",
        }
    ]
    assert helios_refunds(ERIN_ORDER) == []
    assert dry.get_order(ERIN_ORDER)["id"] == ERIN_ORDER  # reads still reach Helios


def test_p07_the_gateway_renews_a_token_helios_rejects(http) -> None:
    """Helios restarted and forgot our token: one 401, a new token, the same request again."""
    gateway = HeliosGateway(http, "helios-demo-client", "demo-secret-not-real-0001")
    assert gateway.get_order(ERIN_ORDER) is not None
    http.app.state.api.tokens.clear()  # type: ignore[attr-defined]
    assert gateway.get_order(ERIN_ORDER) is not None
    assert gateway.get_order("ord_999999") is None


def test_p07_the_gateway_uses_an_injected_transport() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 900})
        return httpx.Response(200, json={"orders": []})

    gateway = HeliosGateway.connect(
        "http://helios.test", "id", "secret", transport=httpx.MockTransport(handler)
    )
    assert gateway.find_orders("a@example.com") == []
    assert seen == ["/oauth/token", "/api/v2/orders"]
