"""Latency under concurrency (lesson 9.11): eight requests at once must be eight model calls at once.

No sleeps and no timing thresholds: `BarrierModel` lets calls through only when all of them are inside the
model together. Code that serialises the calls (a lock held across the model call, a blocked event loop)
never gets two calls inside, the barrier times out, and the test fails with the peak concurrency it saw.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import httpx
import pytest
from helios_ops.costs import Budget, CostLedger, SpendGuard
from helios_ops.service import create_app
from p09_fakes import BarrierModel

N = 8


@pytest.mark.catches("latency-collapse")
def test_drafts_for_different_questions_call_the_model_concurrently(
    make_assistant: Callable[..., Any],
) -> None:
    model = BarrierModel(N)
    assistant = make_assistant(drafter=model)
    with ThreadPoolExecutor(N) as pool:
        drafts = list(pool.map(lambda i: assistant.draft(f"acc_000{i % 5 + 1}", f"question {i}"), range(N)))
    assert len(drafts) == N
    assert model.peak == N


@pytest.mark.catches("latency-collapse")
async def test_streams_over_http_run_concurrently(make_assistant: Callable[..., Any]) -> None:
    model = BarrierModel(N)
    app = create_app(make_assistant(drafter=model))
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://ops.test") as client:

        async def stream(i: int) -> str:
            response = await client.post(
                "/draft/stream", json={"question": f"question {i}"}, headers={"X-Customer-Id": "acc_0001"}
            )
            return response.text

        bodies = await asyncio.gather(*(stream(i) for i in range(N)))
    assert all("event: done" in body for body in bodies), bodies[0]
    assert model.peak == N


@pytest.mark.catches("latency-collapse")
def test_the_spend_guard_does_not_hold_its_lock_during_a_call() -> None:
    guard = SpendGuard(CostLedger(), {}, default=Budget(10.0))
    other_call_done = threading.Event()

    def another_customer() -> None:
        with guard.spend("acc_0002", "draft", 0.01):
            other_call_done.set()

    with guard.spend("acc_0001", "draft", 0.01):  # a slow model call in progress
        threading.Thread(target=another_customer, daemon=True).start()
        assert other_call_done.wait(timeout=2), "the second call waited for the first one's model call"
