"""Checking the X-Helios-Signature header: `t=<unix seconds>,v1=<hex HMAC-SHA256 of "<t>.<raw body>">`.

Anyone can POST to a public URL, so the receiver proves each event came from Helios: only Helios and we know
the shared secret, and an HMAC cannot be computed without it. The timestamp is inside the signed text, so an
attacker cannot change it; checking that it is recent (5 minutes) stops a captured, genuine request from being
replayed later. The comparison is constant-time so the response time leaks nothing about the expected value.
"""

from __future__ import annotations

import hashlib
import hmac

TOLERANCE_SECONDS = 300


class SignatureError(Exception):
    """The webhook is not provably from Helios, or not recent. Answer 401 and do not process it."""


def sign(secret: str, timestamp: int, raw_body: bytes) -> str:
    digest = hmac.new(secret.encode(), f"{timestamp}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify(
    secret: str, header: str | None, raw_body: bytes, *, now: float, tolerance: int = TOLERANCE_SECONDS
) -> None:
    if not header:
        raise SignatureError("missing X-Helios-Signature header")
    try:
        parts = dict(part.split("=", 1) for part in header.split(","))
        timestamp = int(parts["t"])
        received = parts["v1"]
    except (KeyError, ValueError) as exc:
        raise SignatureError("malformed X-Helios-Signature header") from exc
    if abs(now - timestamp) > tolerance:
        raise SignatureError(f"timestamp is {int(now - timestamp)}s away from now (tolerance {tolerance}s)")
    expected = sign(secret, timestamp, raw_body).split("v1=", 1)[1]
    if not hmac.compare_digest(expected, received):
        raise SignatureError("signature does not match")
