"""The customer's egress proxy: approved hosts through, everything else refused and logged."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator

import pytest
from deploy_check import AllowList, check_proxy_log
from helios_deploy.egress_proxy import Target, parse_allow, request_target, serve_proxy, serve_relay


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("CONNECT model.internal:443 HTTP/1.1", ("CONNECT", Target("model.internal", 443), "")),
        ("GET http://ollama:11434/api/embed HTTP/1.1", ("GET", Target("ollama", 11434), "/api/embed")),
        ("GET http://Example.TEST HTTP/1.1", ("GET", Target("example.test", 80), "")),
    ],
)
def test_request_target(line: str, expected: tuple[str, Target, str]) -> None:
    assert request_target(line) == expected


def test_parse_allow() -> None:
    assert parse_allow(["host.docker.internal:11434", " ", "Model.Internal:443"]) == {
        Target("host.docker.internal", 11434),
        Target("model.internal", 443),
    }


@pytest.fixture
async def upstream() -> AsyncIterator[int]:
    """A tiny HTTP server: answers every request with 200 and the request line it saw."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        head = await reader.readuntil(b"\r\n\r\n")
        body = head.split(b"\r\n", 1)[0]
        writer.write(
            b"HTTP/1.1 200 OK\r\nContent-Length: %d\r\nConnection: close\r\n\r\n%s" % (len(body), body)
        )
        await writer.drain()
        writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    yield server.sockets[0].getsockname()[1]
    server.close()


async def _exchange(port: int, data: bytes) -> bytes:
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(data)
    await writer.drain()
    response = await reader.read()
    writer.close()
    return response


async def _proxy(allow: set[Target]) -> tuple[asyncio.Server, int]:
    server = await serve_proxy("127.0.0.1", 0, frozenset(allow))
    return server, server.sockets[0].getsockname()[1]


async def test_plain_http_to_an_approved_host_is_forwarded(
    upstream: int, capsys: pytest.CaptureFixture[str]
) -> None:
    server, port = await _proxy({Target("127.0.0.1", upstream)})
    request = (
        f"GET http://127.0.0.1:{upstream}/api/embed HTTP/1.1\r\nHost: x\r\nProxy-Authorization: y\r\n\r\n"
    )
    response = await _exchange(port, request.encode())
    server.close()
    assert response.startswith(b"HTTP/1.1 200") and response.endswith(b"GET /api/embed HTTP/1.1")
    lines = capsys.readouterr().out.splitlines()
    assert check_proxy_log(lines, AllowList.parse([f"127.0.0.1:{upstream}"])).allowed == {
        f"127.0.0.1:{upstream}": 1
    }


async def test_connect_to_an_approved_host_opens_a_tunnel(upstream: int) -> None:
    server, port = await _proxy({Target("127.0.0.1", upstream)})
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    writer.write(f"CONNECT 127.0.0.1:{upstream} HTTP/1.1\r\n\r\n".encode())
    assert await reader.readuntil(b"\r\n\r\n") == b"HTTP/1.1 200 Connection Established\r\n\r\n"
    writer.write(b"GET /through-the-tunnel HTTP/1.1\r\n\r\n")  # in real life: TLS the proxy cannot read
    assert (await reader.read()).endswith(b"GET /through-the-tunnel HTTP/1.1")
    writer.close()
    server.close()


async def test_anything_else_is_refused_and_logged(capsys: pytest.CaptureFixture[str]) -> None:
    server, port = await _proxy({Target("model.internal", 443)})
    connect = await _exchange(port, b"CONNECT telemetry.vendor.example:443 HTTP/1.1\r\n\r\n")
    wrong_port = await _exchange(port, b"CONNECT model.internal:80 HTTP/1.1\r\n\r\n")
    garbage = await _exchange(port, b"GET /relative HTTP/1.1\r\n\r\n")
    server.close()
    assert connect.startswith(b"HTTP/1.1 403") and wrong_port.startswith(b"HTTP/1.1 403")
    assert garbage.startswith(b"HTTP/1.1 400")
    events = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [(e["decision"], e["host"], e["port"]) for e in events if e["event"] == "egress"] == [
        ("deny", "telemetry.vendor.example", 443),
        ("deny", "model.internal", 80),
    ]


async def test_the_relay_is_the_way_in(upstream: int) -> None:
    server = await serve_relay("127.0.0.1", 0, Target("127.0.0.1", upstream))
    response = await _exchange(server.sockets[0].getsockname()[1], b"GET /healthz HTTP/1.1\r\n\r\n")
    server.close()
    assert response.endswith(b"GET /healthz HTTP/1.1")
