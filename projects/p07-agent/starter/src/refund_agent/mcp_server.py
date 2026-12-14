"""The order lookup as an MCP server, so any MCP client (an IDE, a desktop app, another agent) can use it.

Read-only on purpose: find_orders and get_order, nothing that proposes or issues a refund. Anyone who
connects gets these tools, so the server offers only what is safe for anyone who connects (least
privilege). Run it over stdio:  uv run python -m refund_agent.mcp_server
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from refund_agent.tools import HeliosGateway, OrdersGateway, order_view


def build_server(
    gateway: OrdersGateway, now: Callable[[], datetime] = lambda: datetime.now(UTC)
) -> MCPServer:
    server = MCPServer("helios-orders", instructions="Read-only lookup of Helios orders. It cannot refund.")

    @server.tool(description="List a customer's orders by their email: id, date, status and total.")
    def find_orders(customer_email: str) -> dict[str, Any]:
        return {"orders": [order_view(o, now()) for o in gateway.find_orders(customer_email)]}

    @server.tool(description="Get one order by id (like ord_100303): items, total and refundable balance.")
    def get_order(order_id: str) -> dict[str, Any]:
        order = gateway.get_order(order_id)
        if order is None:
            raise ToolError(  # a deliberate error: its message reaches the client
                f"No order {order_id}. Check the id, or list the customer's orders with find_orders."
            )
        return order_view(order, now())

    return server


if __name__ == "__main__":
    build_server(HeliosGateway.from_env()).run()
