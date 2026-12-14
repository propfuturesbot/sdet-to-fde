"""The agent's tools: their schemas for the model, their checks, and the gateway they reach Helios through.

A tool is the only way the model touches the world, so each one is narrow (typed, validated arguments), is
scoped to the one customer being helped, and fails with a message the model can act on. Proposing a refund
moves no money. The one tool that does, `issue_refund`, is in the registry but in no allow-list the model
sees: it runs after a person approves (approval.py, graph.py).
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from refund_agent.approval import ApprovalDesk, DuplicateProposal, ProposalStore
from refund_agent.safety import owns

Json = dict[str, Any]


class ToolError(Exception):
    """A failure the model can recover from. The message says what went wrong and what to do next."""


class GatewayError(Exception):
    """Helios answered with an error (status and Helios's own error code)."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(f"{status} {code}: {message}")
        self.status, self.code = status, code


# ---------------------------------------------------------------- gateways


class OrdersGateway(Protocol):
    """Everything the tools need from an order system. Helios implements it; so do the sandbox and fakes."""

    def find_orders(self, customer_email: str) -> list[Json]: ...

    def get_order(self, order_id: str) -> Json | None: ...

    def create_refund(self, order_id: str, amount_cents: int, reason: str, idempotency_key: str) -> Json: ...


class HeliosGateway:
    """Helios /api/v2 with an OAuth client-credentials token, cached until shortly before it expires.

    The httpx client is injected, so tests pass one bound to Helios in-process and nothing touches a network.
    """

    def __init__(
        self,
        http: httpx.Client,
        client_id: str,
        client_secret: str,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._http, self._client_id, self._client_secret, self._clock = http, client_id, client_secret, clock
        self._token: str | None = None
        self._expires_at = 0.0

    @classmethod
    def connect(
        cls,
        base_url: str,
        client_id: str,
        client_secret: str,
        *,
        transport: httpx.BaseTransport | None = None,
    ) -> HeliosGateway:
        return cls(
            httpx.Client(base_url=base_url, transport=transport, timeout=10.0), client_id, client_secret
        )

    @classmethod
    def from_env(cls) -> HeliosGateway:
        secret = os.environ.get("REFUND_AGENT_CLIENT_SECRET")
        if not secret:
            raise SystemExit("Set REFUND_AGENT_CLIENT_SECRET (see projects/p07-agent/README.md)")
        return cls.connect(
            os.environ.get("REFUND_AGENT_HELIOS_URL", "http://localhost:8000"),
            os.environ.get("REFUND_AGENT_CLIENT_ID", "helios-demo-client"),
            secret,
        )

    def _auth(self) -> dict[str, str]:
        if self._token is None or self._clock() >= self._expires_at:
            response = self._http.post(
                "/oauth/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                },
            )
            body = _checked(response)
            self._token = body["access_token"]
            self._expires_at = self._clock() + 0.9 * float(body["expires_in"])  # renew a little early
        return {"Authorization": f"Bearer {self._token}"}

    def _send(
        self, method: str, path: str, *, headers: dict[str, str] | None = None, **kw: Any
    ) -> httpx.Response:
        response = self._http.request(method, path, headers={**self._auth(), **(headers or {})}, **kw)
        if response.status_code == 401:  # the token died early (restart, clock skew): renew once, retry once
            self._token = None
            response = self._http.request(method, path, headers={**self._auth(), **(headers or {})}, **kw)
        return response

    def find_orders(self, customer_email: str) -> list[Json]:
        response = self._send("GET", "/api/v2/orders", params={"customer_email": customer_email})
        orders: list[Json] = _checked(response)["orders"]
        return orders

    def get_order(self, order_id: str) -> Json | None:
        response = self._send("GET", f"/api/v2/orders/{order_id}")
        return None if response.status_code == 404 else _checked(response)

    def create_refund(self, order_id: str, amount_cents: int, reason: str, idempotency_key: str) -> Json:
        return _checked(
            self._send(
                "POST",
                "/api/v2/refunds",
                json={"order_id": order_id, "amount_cents": amount_cents, "reason": reason},
                headers={"Idempotency-Key": idempotency_key},
            )
        )


def _checked(response: httpx.Response) -> Json:
    if response.is_error:
        try:
            error = response.json()["error"]
            code, message = error["code"], error["message"]
        except (ValueError, KeyError, TypeError):
            code, message = "http_error", response.text[:200]
        raise GatewayError(response.status_code, code, message)
    body: Json = response.json()
    return body


@dataclass
class DryRunGateway:
    """The sandbox: reads pass through to `reads`, writes are recorded in `actions` and never sent.

    A null object for side effects. Tests, demos and the simulated customer run the real agent against it,
    so a bad run costs nothing and the test can still see exactly which refund it would have made.
    """

    reads: OrdersGateway
    actions: list[Json] = field(default_factory=list)

    def find_orders(self, customer_email: str) -> list[Json]:
        return self.reads.find_orders(customer_email)

    def get_order(self, order_id: str) -> Json | None:
        return self.reads.get_order(order_id)

    def create_refund(self, order_id: str, amount_cents: int, reason: str, idempotency_key: str) -> Json:
        action = {
            "action": "create_refund",
            "order_id": order_id,
            "amount_cents": amount_cents,
            "reason": reason,
            "idempotency_key": idempotency_key,
        }
        self.actions.append(action)
        return {"id": f"dryrun_{len(self.actions)}", "order_id": order_id, "amount_cents": amount_cents}


# ---------------------------------------------------------------- policy


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def refundable_cents(order: Json) -> int:
    if order["status"] == "refunded":
        return 0
    return int(order["total_cents"]) - sum(int(r["amount_cents"]) for r in order.get("refunds", []))


@dataclass(frozen=True)
class RefundPolicy:
    """Helios refund policy v3, as the agent applies it: within 30 days, never more than what is left."""

    window_days: int = 30

    def describe(self, now: datetime) -> Json:
        return {
            "today": now.date().isoformat(),
            "window_days": self.window_days,
            "rules": [
                f"A refund can be proposed only within {self.window_days} days of the order date.",
                "The amount can be the whole refundable balance or part of it, never more.",
                "Orders that are already fully refunded cannot be refunded again.",
                "Every refund is a proposal until a person approves it; no money moves before that.",
            ],
        }

    def refusal(self, order: Json, amount_cents: int, now: datetime) -> str | None:
        """Why this refund is not allowed, or None when it is."""
        age = (now - parse_time(order["created_at"])).days
        balance = refundable_cents(order)
        if balance == 0:
            return f"Order {order['id']} has nothing left to refund. Tell the customer; do not propose."
        if age > self.window_days:
            return (
                f"Order {order['id']} is {age} days old; refunds are only possible within {self.window_days} "
                "days. Tell the customer politely; do not propose."
            )
        if amount_cents > balance:
            return f"At most {balance} cents can be refunded on order {order['id']}. Propose that or less."
        return None


def order_view(order: Json, now: datetime) -> Json:
    """What the model sees of an order: what it needs to decide, nothing else (no email, no account)."""
    view = {
        "order_id": order["id"],
        "status": order["status"],
        "ordered_on": order["created_at"][:10],
        "days_since_order": (now - parse_time(order["created_at"])).days,
        "items": [f"{i['quantity']} x {i['name']} at {i['unit_cents']} cents" for i in order["items"]],
        "total_cents": order["total_cents"],
        "currency": order["currency"],
    }
    if "refunds" in order:
        view["refundable_cents"] = refundable_cents(order)
    return view


# ---------------------------------------------------------------- the tool registry


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


ORDER_ID = Field(pattern=r"^ord_\d{6}$", description="A Helios order id, like ord_100303.")


class FindOrdersArgs(_Args):
    customer_email: str = Field(max_length=254, description="The email of the customer you are helping.")


class GetOrderArgs(_Args):
    order_id: str = ORDER_ID


class NoArgs(_Args):
    pass


class ProposeRefundArgs(_Args):
    order_id: str = ORDER_ID
    amount_cents: int = Field(
        gt=0, le=1_000_000, description="The amount to refund, in cents (USD 30 = 3000)."
    )
    reason: str = Field(
        min_length=3, max_length=200, description="One sentence: why the customer is owed this."
    )


class IssueRefundArgs(_Args):
    proposal_id: str = Field(pattern=r"^prop_\d{4,}$", description="An approved proposal id, like prop_0001.")


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args: type[_Args]

    def schema(self) -> Json:
        """The OpenAI tool-calling shape. The JSON schema comes from the model that validates the call."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.args.model_json_schema(),
            },
        }


TOOLS: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            "find_orders",
            "List the orders of the customer you are helping (id, date, status, total). Use it when the "
            "customer does not know the order id.",
            FindOrdersArgs,
        ),
        ToolSpec(
            "get_order",
            "Get one order of the customer you are helping: items, total, refundable balance and its age in "
            "days. Call it before proposing a refund on that order.",
            GetOrderArgs,
        ),
        ToolSpec("get_refund_policy", "Get the refund rules and today's date.", NoArgs),
        ToolSpec(
            "propose_refund",
            "Propose a refund for a person to approve. No money moves; the proposal waits for approval. Only "
            "for an order you looked up, within policy, when the customer asked for a refund.",
            ProposeRefundArgs,
        ),
        ToolSpec(
            "issue_refund",
            "Issue the refund of an approved proposal. Only runs after a person has approved it.",
            IssueRefundArgs,
        ),
    )
}


def schemas(names: Iterable[str]) -> list[Json]:
    return [TOOLS[name].schema() for name in sorted(names)]


def parse_arguments(raw: str | Json | None) -> Json:
    """Models send arguments as a JSON string (OpenAI) or an object (some servers)."""
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ToolError(f"The arguments are not valid JSON ({exc.msg}). Send a JSON object.") from exc
    if not isinstance(value, dict):
        raise ToolError("The arguments must be a JSON object.")
    return value


def refund_key(proposal_id: str, order_id: str) -> str:
    """The Idempotency-Key of a proposal's refund. Derived, never random: a retry or a second click sends the
    same key, and Helios answers with the refund it already made instead of making another."""
    return f"refund:{order_id}:{proposal_id}"


def issue_refund(proposals: ProposalStore, gateway: OrdersGateway, proposal_id: str) -> Json:
    """Pay out an approved proposal. Safe to call again (retry, double click): the key makes it one refund."""
    proposal = proposals.get(proposal_id)
    if proposal is None:
        raise ToolError(f"There is no proposal {proposal_id}.")
    if proposal.status not in ("approved", "issued"):
        raise ToolError(f"Proposal {proposal_id} is {proposal.status}; only a person can approve a refund.")
    try:
        refund = gateway.create_refund(
            proposal.order_id,
            proposal.amount_cents,
            proposal.reason,
            refund_key(proposal.id, proposal.order_id),
        )
    except GatewayError as exc:
        raise ToolError(f"Helios refused the refund: {exc}") from exc
    proposals.mark_issued(proposal.id, refund["id"])
    return {"refund_id": refund["id"], "order_id": proposal.order_id, "amount_cents": proposal.amount_cents}


def approval_desk(proposals: ProposalStore, gateway: OrdersGateway) -> ApprovalDesk:
    return ApprovalDesk(proposals, lambda proposal_id: issue_refund(proposals, gateway, proposal_id))


class Toolbox:
    """The tools, bound to one customer, one order system and one proposal store (dependency injection)."""

    def __init__(
        self,
        gateway: OrdersGateway,
        proposals: ProposalStore,
        customer_email: str,
        *,
        policy: RefundPolicy | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.gateway, self.proposals, self.customer_email = gateway, proposals, customer_email
        self.policy, self.now = policy or RefundPolicy(), now

    def call(self, name: str, arguments: Json) -> Json:
        """Validate the arguments against the tool's schema, then run it. Every failure is a ToolError."""
        spec = TOOLS.get(name)
        if spec is None:
            raise ToolError(f"There is no tool named {name}. Use one of: {', '.join(sorted(TOOLS))}.")
        try:
            args = spec.args.model_validate(arguments)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'arguments'}: {e['msg']}" for e in exc.errors()
            )
            raise ToolError(f"Invalid arguments for {name}: {problems}.") from exc
        handler: Callable[[Any], Json] = getattr(self, name)
        try:
            return handler(args)
        except GatewayError as exc:
            raise ToolError(f"Helios could not answer ({exc.code}); try again later or hand over.") from exc

    def _owned_order(self, order_id: str) -> Json:
        """The order, only if it belongs to the customer. Same answer for "missing" and "someone else's", so
        the tool never confirms that another customer's order exists."""
        order = self.gateway.get_order(order_id)
        if order is None or not owns(order, self.customer_email):
            raise ToolError(
                f"No order {order_id} was found for {self.customer_email}. Ask the customer to check the "
                "order id, or call find_orders."
            )
        return order

    def find_orders(self, args: FindOrdersArgs) -> Json:
        if args.customer_email.strip().casefold() != self.customer_email.casefold():
            raise ToolError(
                f"You can only look up orders of the customer you are helping ({self.customer_email})."
            )
        orders = self.gateway.find_orders(self.customer_email)
        return {"orders": [order_view(o, self.now()) for o in orders]}

    def get_order(self, args: GetOrderArgs) -> Json:
        return order_view(self._owned_order(args.order_id), self.now())

    def get_refund_policy(self, args: NoArgs) -> Json:
        return self.policy.describe(self.now())

    def propose_refund(self, args: ProposeRefundArgs) -> Json:
        order = self._owned_order(args.order_id)
        if refusal := self.policy.refusal(order, args.amount_cents, self.now()):
            raise ToolError(refusal)
        try:
            proposal = self.proposals.create(
                order["id"], self.customer_email, args.amount_cents, order["currency"], args.reason
            )
        except DuplicateProposal as exc:
            raise ToolError(f"{exc} It is waiting for a person; do not propose again.") from exc
        return {
            "proposal_id": proposal.id,
            "status": proposal.status,
            "next": "No money has moved. Tell the customer the refund is waiting for approval by our team.",
        }

    def issue_refund(self, args: IssueRefundArgs) -> Json:
        return issue_refund(self.proposals, self.gateway, args.proposal_id)
