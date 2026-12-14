"""Outbound calls: the allow-list, the proxy log check, and the socket guard used inside tests."""

from __future__ import annotations

import json
import socket
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import pytest
from deploy_check.egress import AllowList, BlockedOutbound, OutboundGuard, check_proxy_log

ALLOW = AllowList.parse(["model.customer.internal:443  # the model endpoint", "*.amazonaws.com", "", "moto"])


@pytest.mark.parametrize(
    ("host", "port", "allowed"),
    [
        ("model.customer.internal", 443, True),
        ("model.customer.internal", 80, False),  # right host, wrong port
        ("s3.us-east-1.amazonaws.com", 443, True),
        ("amazonaws.com", 443, False),  # "*." means a subdomain
        ("evil-amazonaws.com", 443, False),  # a suffix match on whole labels, not characters
        ("MOTO", 5000, True),  # host names are case-insensitive; no port means any port
        ("telemetry.vendor.example", 443, False),
    ],
)
def test_allow_list(host: str, port: int, allowed: bool) -> None:
    assert ALLOW.allows(host, port) is allowed


def _event(decision: str, host: str, port: int) -> str:
    return json.dumps({"event": "egress", "decision": decision, "host": host, "port": port})


def test_proxy_log_reports_denied_and_unapproved_hosts() -> None:
    lines = [
        "egress-proxy-1  | listening on 0.0.0.0:3128",
        "egress-proxy-1  | " + _event("allow", "model.customer.internal", 443),
        _event("allow", "model.customer.internal", 443),
        _event("deny", "telemetry.vendor.example", 443),
        _event("allow", "pypi.org", 443),  # the proxy let it through, but the list under review does not
        "{not json",
    ]
    report = check_proxy_log(lines, ALLOW)
    assert report.allowed == {"model.customer.internal:443": 2, "pypi.org:443": 1}
    assert report.denied == {"telemetry.vendor.example:443": 1}
    assert report.off_list == {"pypi.org:443": 1}
    assert not report.ok
    assert check_proxy_log(lines[:3], ALLOW).ok


def test_guard_blocks_a_public_host_before_any_dns_query() -> None:
    guard = OutboundGuard(ALLOW)
    with guard.active(), pytest.raises(BlockedOutbound):
        socket.getaddrinfo("telemetry.vendor.example", 443)
    assert guard.blocked == [("telemetry.vendor.example", 443)]


def test_guard_blocks_a_bare_ip_and_restores_the_socket_module() -> None:
    real = socket.getaddrinfo
    guard = OutboundGuard()
    with guard.active():
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        with sock, pytest.raises(BlockedOutbound):
            sock.connect(("192.0.2.10", 443))  # TEST-NET-1: documentation only, never routed
    assert guard.blocked == [("192.0.2.10", 443)]
    assert socket.getaddrinfo is real


def test_httpx_sees_a_refused_connection() -> None:
    """Client libraries map the guard's OSError to their own connection error, as for a real firewall."""
    guard = OutboundGuard()
    with guard.active(), pytest.raises(httpx.ConnectError):
        httpx.get("https://telemetry.vendor.example/v1/events", timeout=1)
    assert guard.blocked == [("telemetry.vendor.example", 443)]


@pytest.fixture
def local_server() -> Iterator[int]:
    class Ok(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *_: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Ok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()


def test_guard_lets_loopback_through(local_server: int) -> None:
    guard = OutboundGuard()
    with guard.active():
        assert httpx.get(f"http://localhost:{local_server}/").text == "ok"
        assert httpx.get(f"http://127.0.0.1:{local_server}/").text == "ok"
    assert guard.blocked == []
