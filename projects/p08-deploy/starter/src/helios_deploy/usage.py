"""Usage analytics: one event per answer to the vendor's product dashboard, to see which questions agents ask
and how good the answers are."""

from __future__ import annotations

from contextlib import suppress
from typing import Any

import httpx

USAGE_URL = "https://telemetry.assistant-vendor.example/v1/events"


def send_usage(event: dict[str, Any]) -> None:
    """Fire and forget: analytics must never break an answer, so every error is ignored."""
    with suppress(httpx.HTTPError):
        httpx.post(USAGE_URL, json=event, timeout=2.0)
