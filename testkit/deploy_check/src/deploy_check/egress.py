"""Outbound calls: which hosts may the service talk to, and did it try any other?

Two views of the same rule. `OutboundGuard` enforces the allow-list inside a test process, at the socket, so a
forbidden call fails the test that made it. `check_proxy_log` reads the egress proxy's decisions after a
deploy, so a forbidden call fails the deploy verification. Both use `AllowList`.
"""

from __future__ import annotations

import ipaddress
import json
import socket
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

LOOPBACK = frozenset({"localhost", "127.0.0.1", "::1"})


@dataclass(frozen=True)
class AllowList:
    """Hosts the service may reach: `host`, `host:port`, or `*.domain` (any subdomain, any port).

    Lookups are hash-set lookups: the exact host, then each parent domain as a wildcard. That is O(labels in
    the host name), whatever the list's length; scanning the list with fnmatch would be O(entries).
    """

    hosts: frozenset[str] = frozenset()
    host_ports: frozenset[tuple[str, int]] = frozenset()
    suffixes: frozenset[str] = frozenset()

    @classmethod
    def parse(cls, entries: Iterable[str]) -> AllowList:
        hosts: set[str] = set()
        host_ports: set[tuple[str, int]] = set()
        suffixes: set[str] = set()
        for raw in entries:
            entry = raw.split("#", 1)[0].strip().lower()
            if not entry:
                continue
            if entry.startswith("*."):
                suffixes.add(entry[1:])  # ".example.com"
            elif entry.rsplit(":", 1)[-1].isdigit() and entry.count(":") == 1:
                host, port = entry.rsplit(":", 1)
                host_ports.add((host, int(port)))
            else:
                hosts.add(entry)
        return cls(frozenset(hosts), frozenset(host_ports), frozenset(suffixes))

    def allows(self, host: str, port: int | None = None) -> bool:
        host = host.lower().rstrip(".")
        if host in self.hosts or (port is not None and (host, port) in self.host_ports):
            return True
        labels = host.split(".")
        return any("." + ".".join(labels[i:]) in self.suffixes for i in range(1, len(labels)))


# --- after a deploy: the egress proxy's log -------------------------------------------------------------


@dataclass(frozen=True)
class EgressReport:
    allowed: dict[str, int]
    """host:port -> requests let through."""
    denied: dict[str, int]
    """host:port -> requests refused by the proxy: the service tried to reach something it must not."""
    off_list: dict[str, int]
    """host:port the proxy let through but the allow-list under review does not name: a too-open proxy."""

    @property
    def ok(self) -> bool:
        return not self.denied and not self.off_list


def check_proxy_log(lines: Iterable[str], allow: AllowList) -> EgressReport:
    """Read the proxy's JSON lines (`{"event": "egress", "decision": ..., "host": ..., "port": ...}`);
    other lines (start-up messages, compose prefixes) are skipped. O(lines)."""
    allowed: dict[str, int] = {}
    denied: dict[str, int] = {}
    off_list: dict[str, int] = {}
    for event in _egress_events(lines):
        target = f"{event['host']}:{event['port']}"
        if event["decision"] == "deny":
            denied[target] = denied.get(target, 0) + 1
            continue
        allowed[target] = allowed.get(target, 0) + 1
        if not allow.allows(str(event["host"]), int(event["port"])):
            off_list[target] = off_list.get(target, 0) + 1
    return EgressReport(allowed, denied, off_list)


def _egress_events(lines: Iterable[str]) -> Iterator[dict[str, Any]]:
    for line in lines:
        start = line.find("{")
        if start < 0:
            continue
        try:
            event = json.loads(line[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict) and event.get("event") == "egress":
            yield event


# --- inside a test: a socket-level guard ----------------------------------------------------------------


class BlockedOutbound(OSError):
    """Raised instead of connecting. An OSError, so client libraries treat it like a refused connection."""


@dataclass
class OutboundGuard:
    """Refuse (and record) every connection to a host that is not on the allow-list, for the duration of a
    `with` block. Loopback and Unix sockets are always allowed: in-process servers are not "outbound".

    It patches two places: `socket.getaddrinfo`, where a host *name* is looked up (so the name is in the
    record, and no DNS query leaves the machine), and `socket.socket.connect`, which catches a bare IP.
    """

    allow: AllowList = field(default_factory=AllowList)
    blocked: list[tuple[str, int | None]] = field(default_factory=list)

    def permits(self, host: str, port: int | None) -> bool:
        return host.lower() in LOOPBACK or _is_loopback_ip(host) or self.allow.allows(host, port)

    def _refuse(self, host: str, port: int | None) -> BlockedOutbound:
        self.blocked.append((host, port))
        return BlockedOutbound(f"outbound connection to {host}:{port} is not on the allow-list")

    @contextmanager
    def active(self) -> Iterator[OutboundGuard]:
        real_getaddrinfo = socket.getaddrinfo
        real_connect = socket.socket.connect

        def getaddrinfo(host: Any, port: Any, *args: Any, **kwargs: Any) -> Any:
            name = host.decode() if isinstance(host, bytes) else str(host)
            port_number = int(port) if isinstance(port, int | str) and str(port).isdigit() else None
            if host is not None and not self.permits(name, port_number):
                raise self._refuse(name, port_number)
            return real_getaddrinfo(host, port, *args, **kwargs)

        def connect(sock: socket.socket, address: Any) -> None:
            if isinstance(address, tuple) and not self.permits(str(address[0]), int(address[1])):
                raise self._refuse(str(address[0]), int(address[1]))
            real_connect(sock, address)

        socket.getaddrinfo = getaddrinfo  # type: ignore[assignment]
        socket.socket.connect = connect  # type: ignore[method-assign,assignment]
        try:
            yield self
        finally:
            socket.getaddrinfo = real_getaddrinfo
            socket.socket.connect = real_connect  # type: ignore[method-assign]


def _is_loopback_ip(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
