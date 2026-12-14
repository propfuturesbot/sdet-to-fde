"""Load test for the streaming draft endpoint: time to first token, not just total time.

Locust times a request until its response *starts* unless told otherwise, and for a stream that is the
headers, not the first word. So each request reads the stream itself and reports two extra measurements
through Locust's request event: "TTFT" (the first `data:` event) and "stream total" (the `done` event).
They land in the stats CSV next to the HTTP row, where `python -m ops_check load-check` applies the
thresholds.

    uv run python -m helios_ops serve --port 8109 &
    uv run locust -f projects/p09-operate/load/locustfile.py --host http://127.0.0.1:8109 \
        --headless -u 20 -r 20 -t 20s --csv runs/load --only-summary
    uv run python -m ops_check load-check runs/load_stats.csv -t 'TTFT:p95<=1500' \
        -t 'stream total:p95<=3000' -t 'Aggregated:failure_rate<=0.01'
"""

from __future__ import annotations

import random
import time

from locust import HttpUser, between, task

QUESTIONS = [
    "What is my first-response SLA?",
    "How do I reset my password?",
    "Can I get a refund for last month?",
    "How do I set up SSO with Okta?",
    "Why is the API returning 429?",
]


class AgentDraftingReplies(HttpUser):
    wait_time = between(0.5, 1.5)

    @task
    def stream_a_draft(self) -> None:
        customer = f"acc_{random.randint(1, 60):04d}"
        # A unique question per request: a load test that hits the cache measures the cache, not the model.
        question = f"{random.choice(QUESTIONS)} (ref {random.getrandbits(32):08x})"
        started = time.perf_counter()
        first: float | None = None
        with self.client.post(
            "/draft/stream",
            json={"question": question},
            headers={"X-Customer-Id": customer},
            stream=True,
            catch_response=True,
            name="/draft/stream",
        ) as response:
            if response.status_code != 200:
                response.failure(f"status {response.status_code}")
                return
            finished = False
            for line in response.iter_lines():
                if first is None and line.startswith(b"data:"):
                    first = time.perf_counter()
                if line.startswith(b"event: done"):
                    finished = True
                elif line.startswith(b"event: error"):
                    response.failure("error event in the stream")
                    return
            if not finished or first is None:
                response.failure("stream ended without a done event")
                return
            response.success()
        total = time.perf_counter()
        fire = self.environment.events.request.fire
        for name, at in (("TTFT", first), ("stream total", total)):
            fire(
                request_type="SSE",
                name=name,
                response_time=(at - started) * 1000,
                response_length=0,
                exception=None,
                context={},
            )
