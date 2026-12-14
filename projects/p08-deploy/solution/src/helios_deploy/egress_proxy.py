"""The customer's egress proxy: the only way out of the internal network, to approved hosts only (8.13).

Clients find it through `HTTPS_PROXY` / `HTTP_PROXY` (httpx, boto3 and urllib all honour them). It speaks
the two forms of forward proxying:

- `CONNECT host:443`: for HTTPS. The proxy opens a TCP tunnel and never sees inside the TLS; the host name in
  the CONNECT line is all it can judge, and all it needs.
- `GET http://host:port/path`: for plain HTTP (a local model endpoint). The request line carries the full URL.

The decision is made on the *name* before any DNS lookup, so a denied host is never even resolved. Every
decision is one JSON line on stdout, which the deploy verification reads (`deploy_check egress`).

`relay` is the other direction: a plain TCP forwarder that plays the customer's load balancer, the one way in.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Iterable
from dataclasses import dataclass

MAX_HEADER_BYTES = 64 * 1024


@dataclass(frozen=True)
class Target:
    host: str
    port: int

    def __str__(self) -> str:
        return f"{self.host}:{self.port}"


def parse_allow(entries: Iterable[str]) -> frozenset[Target]:
    """`host:port` entries (comma or newline separated). No wildcards: an egress rule should name the
    exact endpoint, and an exact set lookup is O(1) and impossible to over-match."""
    targets = set()
    for entry in entries:
        entry = entry.strip().lower()
        if entry:
            host, _, port = entry.rpartition(":")
            targets.add(Target(host, int(port)))
    return frozenset(targets)


def request_target(request_line: str) -> tuple[str, Target, str]:
    """(method, target, origin-form path) from `CONNECT h:p HTTP/1.1` or `GET http://h:p/x HTTP/1.1`."""
    method, uri, _version = request_line.split(" ", 2)
    if method.upper() == "CONNECT":
        host, _, port = uri.rpartition(":")
        return method, Target(host.lower(), int(port)), ""
    if not uri.lower().startswith("http://"):
        raise ValueError("only absolute http:// URLs or CONNECT are proxied")
    authority, slash, path = uri[len("http://") :].partition("/")
    host, _, port = authority.rpartition(":") if ":" in authority else (authority, "", "80")
    return method, Target(host.lower(), int(port)), slash + path


def log_decision(decision: str, method: str, target: Target, client: str) -> None:
    event = {
        "event": "egress",
        "decision": decision,
        "method": method,
        "host": target.host,
        "port": target.port,
    }
    print(json.dumps({"ts": round(time.time(), 3), **event, "client": client}), flush=True)


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, asyncio.CancelledError):
        pass
    finally:
        writer.close()


Stream = tuple[asyncio.StreamReader, asyncio.StreamWriter]


async def splice(a: Stream, b: Stream) -> None:
    """Copy bytes both ways until either side closes."""
    await asyncio.gather(pipe(a[0], b[1]), pipe(b[0], a[1]))


class EgressProxy:
    def __init__(self, allow: frozenset[Target]) -> None:
        self.allow = allow

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        client = str(writer.get_extra_info("peername", ("?",))[0])
        try:
            head = await reader.readuntil(b"\r\n\r\n")
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError):
            writer.close()
            return
        lines = head.decode("latin-1").split("\r\n")
        try:
            method, target, path = request_target(lines[0])
        except ValueError:
            await self._reply(writer, b"400 Bad Request")
            return
        if target not in self.allow:
            log_decision("deny", method, target, client)
            await self._reply(writer, b"403 Forbidden")
            return
        try:
            upstream = await asyncio.wait_for(asyncio.open_connection(target.host, target.port), timeout=10)
        except (OSError, TimeoutError):
            log_decision("error", method, target, client)
            await self._reply(writer, b"502 Bad Gateway")
            return
        log_decision("allow", method, target, client)
        if method.upper() == "CONNECT":
            writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        else:
            upstream[1].write(_origin_form(method, path, lines[1:]))
        await writer.drain()
        await splice((reader, writer), upstream)

    @staticmethod
    async def _reply(writer: asyncio.StreamWriter, status: bytes) -> None:
        writer.write(b"HTTP/1.1 " + status + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        await writer.drain()
        writer.close()


def _origin_form(method: str, path: str, headers: list[str]) -> bytes:
    """Rewrite `GET http://h/x` to `GET /x`, drop the proxy's own headers, and close after one response
    (one request per connection keeps the proxy simple and every request logged)."""
    kept = [h for h in headers if h and not h.lower().startswith(("proxy-", "connection:"))]
    lines = [f"{method} {path or '/'} HTTP/1.1", *kept, "Connection: close", "", ""]
    return "\r\n".join(lines).encode("latin-1")


async def serve_proxy(host: str, port: int, allow: frozenset[Target]) -> asyncio.Server:
    server = await asyncio.start_server(EgressProxy(allow).handle, host, port, limit=MAX_HEADER_BYTES)
    print(json.dumps({"event": "listening", "port": port, "allow": sorted(map(str, allow))}), flush=True)
    return server


async def serve_relay(host: str, port: int, upstream: Target) -> asyncio.Server:
    """Forward every TCP connection to `upstream`: the load balancer in front of the private service."""

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            connection = await asyncio.open_connection(upstream.host, upstream.port)
        except OSError:
            writer.close()
            return
        await splice((reader, writer), connection)

    return await asyncio.start_server(handle, host, port)
