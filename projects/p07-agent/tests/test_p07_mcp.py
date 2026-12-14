"""The order lookup as an MCP server, used in-process by the SDK's own client: tools listed, tools called."""

from __future__ import annotations

import json

from mcp import Client
from p07_harness import NOW
from refund_agent.mcp_server import build_server


async def test_p07_the_mcp_server_offers_read_only_order_tools(gateway) -> None:
    async with Client(build_server(gateway, now=lambda: NOW)) as client:
        tools = {tool.name: tool for tool in (await client.list_tools()).tools}
    assert set(tools) == {"find_orders", "get_order"}  # nothing that proposes or issues a refund
    assert tools["get_order"].input_schema["required"] == ["order_id"]


async def test_p07_an_mcp_client_can_look_up_an_order(gateway) -> None:
    async with Client(build_server(gateway, now=lambda: NOW)) as client:
        found = await client.call_tool("get_order", {"order_id": "ord_100303"})
        missing = await client.call_tool("get_order", {"order_id": "ord_999999"})
    assert json.loads(found.content[0].text)["refundable_cents"] == 7500
    assert missing.is_error and "No order ord_999999" in missing.content[0].text
