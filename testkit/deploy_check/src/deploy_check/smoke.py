"""Smoke tests after a deploy: three checks that prove the service is up, in order of depth.

1. *Alive*: the process answers `/healthz` (and is the version we just deployed, not the old container).
2. *Ready*: `/readyz` says its dependencies answer (storage reachable, documents indexed).
3. *Working*: one real question through the whole path (storage -> index -> model -> answer with citations).

Each check only means something if the one before passed, so the run stops at the first failure. The first
check is retried with exponential backoff while the container starts; the others are not, because a deployed
service that is alive but not ready after its start-up window is the failure we are looking for.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

DEFAULT_QUESTION = "How long is a Helios API access token valid?"


@dataclass(frozen=True)
class SmokeResult:
    name: str
    ok: bool
    detail: str


def wait_alive(
    client: httpx.Client, timeout_s: float = 60.0, sleep: Callable[[float], None] = time.sleep
) -> httpx.Response | None:
    """GET /healthz until it answers 200, backing off 0.5 s, 1 s, 2 s ... (capped at 5 s)."""
    deadline, delay = time.monotonic() + timeout_s, 0.5
    while True:
        try:
            response = client.get("/healthz")
            if response.status_code == 200:
                return response
        except httpx.TransportError:
            pass
        if time.monotonic() + delay > deadline:
            return None
        sleep(delay)
        delay = min(delay * 2, 5.0)


def run_smoke(
    client: httpx.Client,
    expect_version: str | None = None,
    question: str = DEFAULT_QUESTION,
    timeout_s: float = 60.0,
    sleep: Callable[[float], None] = time.sleep,
) -> list[SmokeResult]:
    results: list[SmokeResult] = []

    alive = wait_alive(client, timeout_s, sleep)
    if alive is None:
        return [SmokeResult("alive", False, f"/healthz did not answer 200 within {timeout_s:.0f}s")]
    version = client.get("/version").json().get("version")
    if expect_version and version != expect_version:
        return [SmokeResult("alive", False, f"running version {version}, expected {expect_version}")]
    results.append(SmokeResult("alive", True, f"version {version}"))

    ready = client.get("/readyz")
    checks = (
        ready.json().get("checks", {})
        if ready.headers.get("content-type", "").startswith("application/json")
        else {}
    )
    results.append(SmokeResult("ready", ready.status_code == 200, f"HTTP {ready.status_code} {checks}"))
    if not results[-1].ok:
        return results

    answer = client.post("/ask", json={"question": question})
    body = answer.json() if answer.status_code == 200 else {}
    working = answer.status_code == 200 and not body.get("refused") and bool(body.get("citations"))
    detail = (
        f"{len(body.get('citations', []))} citation(s)"
        if working
        else f"HTTP {answer.status_code} {answer.text[:200]}"
    )
    results.append(SmokeResult("working", working, detail))
    return results
