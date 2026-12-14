"""Rate limiting, rate-limit headers, and the latency / error_rate faults."""

from __future__ import annotations

import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios.main import create_app
from helios.settings import Settings

CLIENT = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}
SECOND = {"client_id": "helios-second-client", "client_secret": "demo-secret-not-real-0002"}


class Clock:
    def __init__(self, t: float = 1_800_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def _auth(client: TestClient, creds: dict[str, str] = CLIENT) -> dict[str, str]:
    return {"Authorization": f"Bearer {client.post('/oauth/token', data=creds).json()['access_token']}"}


def test_rate_limit_headers_on_every_api_response(client: TestClient) -> None:
    auth = _auth(client)
    ok = client.get("/api/v2/accounts", headers=auth)
    missing = client.get("/api/v2/tickets/99999", headers=auth)
    unauth = client.get("/api/v2/accounts")
    for r in (ok, missing, unauth):
        assert r.headers["X-RateLimit-Limit"] == "120"
        assert int(r.headers["X-RateLimit-Remaining"]) >= 0
        assert int(r.headers["X-RateLimit-Reset"]) > 0
    assert int(missing.headers["X-RateLimit-Remaining"]) == int(ok.headers["X-RateLimit-Remaining"]) - 1
    assert "X-RateLimit-Limit" not in client.get("/health").headers


def test_429_with_retry_after_then_window_resets(app: FastAPI, client: TestClient) -> None:
    clock = Clock(1_800_000_000.0 + 15)  # 15 s into a minute window
    app.state.api.clock = clock
    app.state.faults.update({"rate_limit_per_minute": 3})
    auth = _auth(client)
    remaining = [
        client.get("/api/v2/accounts/acc_0001", headers=auth).headers["X-RateLimit-Remaining"]
        for _ in range(3)
    ]
    assert remaining == ["2", "1", "0"]
    r = client.get("/api/v2/accounts/acc_0001", headers=auth)
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited"
    assert r.headers["Retry-After"] == "45"
    assert r.headers["X-RateLimit-Reset"] == str(1_800_000_060)
    assert r.headers["X-RateLimit-Remaining"] == "0"
    clock.t += 45
    assert client.get("/api/v2/accounts/acc_0001", headers=auth).status_code == 200


def test_rate_limit_is_per_client(app: FastAPI, client: TestClient) -> None:
    app.state.faults.update({"rate_limit_per_minute": 2})
    first, second = _auth(client), _auth(client, SECOND)
    for _ in range(2):
        assert client.get("/api/v2/accounts/acc_0001", headers=first).status_code == 200
    assert client.get("/api/v2/accounts/acc_0001", headers=first).status_code == 429
    assert client.get("/api/v2/accounts/acc_0001", headers=second).status_code == 200
    # Two tokens of the same client share the budget.
    assert client.get("/api/v2/accounts/acc_0001", headers=_auth(client)).status_code == 429
    # The token endpoint itself is not limited.
    assert client.post("/oauth/token", data=CLIENT).status_code == 200


def test_rate_limit_from_settings(settings: Settings) -> None:
    settings.rate_limit_per_minute = 1
    with TestClient(create_app(settings)) as client:
        auth = _auth(client)
        assert client.get("/api/v2/accounts/acc_0001", headers=auth).status_code == 200
        assert client.get("/api/v2/accounts/acc_0001", headers=auth).status_code == 429


def test_latency_fault(app: FastAPI, client: TestClient) -> None:
    auth = _auth(client)
    app.state.faults.update({"latency_ms": 150})
    start = time.perf_counter()
    assert client.get("/api/v2/accounts/acc_0001", headers=auth).status_code == 200
    assert time.perf_counter() - start >= 0.15
    start = time.perf_counter()
    client.get("/health")
    assert time.perf_counter() - start < 0.15


def test_error_rate_one_always_503(app: FastAPI, client: TestClient) -> None:
    auth = _auth(client)
    app.state.faults.update({"error_rate": 1.0})
    for _ in range(5):
        r = client.get("/api/v2/accounts/acc_0001", headers=auth)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "service_unavailable"
        assert "X-RateLimit-Limit" in r.headers
    assert client.post("/oauth/token", data=CLIENT).status_code == 200


def _statuses(settings: Settings, n: int) -> list[int]:
    app = create_app(settings)
    with TestClient(app) as client:
        auth = _auth(client)
        app.state.faults.update({"error_rate": 0.3})
        return [client.get("/api/v2/accounts/acc_0001", headers=auth).status_code for _ in range(n)]


def test_error_rate_is_deterministic_and_roughly_right(settings: Settings) -> None:
    first = _statuses(settings, 100)
    assert first == _statuses(settings, 100)
    assert set(first) == {200, 503}
    assert 15 <= first.count(503) <= 45
