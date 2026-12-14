"""The mock helpdesk: the happy path, then each fault switch doing exactly what it says."""

from __future__ import annotations

import hashlib
import hmac
import json

import httpx
from mock_helpdesk import CLIENT_ID, WEBHOOK_SECRET, FakeClock, MockHelpdesk, TokenBucket


async def read_all(http: httpx.AsyncClient, auth: dict[str, str], limit: int = 50) -> list[int]:
    ids, cursor = [], None
    while True:
        params = {"limit": limit, **({"cursor": cursor} if cursor else {})}
        body = (await http.get("/api/v2/tickets", params=params, headers=auth)).json()
        ids += [t["id"] for t in body["tickets"]]
        if body["next_cursor"] is None:
            return ids
        cursor = body["next_cursor"]


async def test_mock_helpdesk_token_and_cursor_pages(http: httpx.AsyncClient, auth: dict[str, str]) -> None:
    assert await read_all(http, auth) == list(range(10001, 10121))


async def test_mock_helpdesk_rejects_wrong_credentials(http: httpx.AsyncClient) -> None:
    response = await http.post("/oauth/token", data={"client_id": CLIENT_ID, "client_secret": "nope"})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "invalid_client"


async def test_mock_helpdesk_updated_since_and_create(http: httpx.AsyncClient, auth: dict[str, str]) -> None:
    body = {"account_id": "acc_0001", "subject": "New", "body": "Hi", "requester_email": "a@example.test"}
    created = (await http.post("/api/v2/tickets", json=body, headers=auth)).json()
    assert created["id"] == 10121
    since = {"updated_since": created["updated_at"]}
    listed = (await http.get("/api/v2/tickets", params=since, headers=auth)).json()
    assert [t["id"] for t in listed["tickets"]] == [10121]
    assert (await http.get("/api/v2/tickets/10121", headers=auth)).json() == created


async def test_mock_helpdesk_slow(http: httpx.AsyncClient, auth: dict[str, str], clock: FakeClock) -> None:
    await http.post("/_faults", json={"slow": 2500})
    before = clock.now
    assert (await http.get("/api/v2/tickets/10001", headers=auth)).status_code == 200
    assert clock.now - before == 2.5


async def test_mock_helpdesk_rate_limited(
    http: httpx.AsyncClient, auth: dict[str, str], clock: FakeClock
) -> None:
    await http.post("/_faults", json={"rate_limited": 3, "refill_per_second": 0.5})
    codes = [(await http.get("/api/v2/tickets/10001", headers=auth)).status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]
    limited = await http.get("/api/v2/tickets/10001", headers=auth)
    assert limited.headers["Retry-After"] == "2"  # one token at 0.5 per second
    await clock.sleep(2)
    assert (await http.get("/api/v2/tickets/10001", headers=auth)).status_code == 200


def test_mock_helpdesk_token_bucket_refills_lazily() -> None:
    bucket = TokenBucket(capacity=2, rate=1.0, tokens=2, updated=0.0)
    assert [bucket.take(0.0), bucket.take(0.0)] == [0.0, 0.0]
    assert bucket.take(0.25) == 0.75  # a quarter token back, three quarters to go
    assert bucket.take(1.0) == 0.0
    assert bucket.take(100.0) == 0.0 and bucket.tokens == 1  # refill never exceeds capacity


async def test_mock_helpdesk_unauthorized(http: httpx.AsyncClient, auth: dict[str, str]) -> None:
    await http.post("/_faults", json={"unauthorized": True})
    response = await http.get("/api/v2/tickets", headers=auth)
    assert response.status_code == 401 and response.json()["error"]["code"] == "unauthorized"
    await http.delete("/_faults")
    assert (await http.get("/api/v2/tickets", headers=auth)).status_code == 200


async def test_mock_helpdesk_expire_token_after(http: httpx.AsyncClient, auth: dict[str, str]) -> None:
    await http.post("/_faults", json={"expire_token_after": 2})
    codes = [(await http.get("/api/v2/tickets/10001", headers=auth)).status_code for _ in range(3)]
    assert codes == [200, 200, 401]
    assert (await http.get("/api/v2/tickets/10001", headers=auth)).json()["error"]["code"] == "invalid_token"


async def test_mock_helpdesk_changed_schema(http: httpx.AsyncClient, auth: dict[str, str]) -> None:
    await http.post("/_faults", json={"changed_schema": True})
    ticket = (await http.get("/api/v2/tickets/10001", headers=auth)).json()
    assert "requester_email" not in ticket
    assert ticket["requester"] == {"email": "user1@example.test"}


async def test_mock_helpdesk_missing_page(http: httpx.AsyncClient, auth: dict[str, str]) -> None:
    await http.post("/_faults", json={"missing_page": True})
    page = (await http.get("/api/v2/tickets", params={"limit": 10}, headers=auth)).json()
    page2 = (await http.get("/api/v2/tickets", params={"cursor": page["next_cursor"]}, headers=auth)).json()
    response = await http.get("/api/v2/tickets", params={"cursor": page2["next_cursor"]}, headers=auth)
    assert response.status_code == 404


async def test_mock_helpdesk_unknown_fault_is_rejected(http: httpx.AsyncClient) -> None:
    assert (await http.post("/_faults", json={"flaky": True})).status_code == 422


def _valid(raw: bytes, header: str, secret: str) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(","))
    expected = hmac.new(secret.encode(), f"{parts['t']}.".encode() + raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, parts["v1"])


def test_mock_helpdesk_webhooks_signed_and_forged(mock: MockHelpdesk) -> None:
    raw, headers = mock.webhook("ticket.created", mock.tickets[0])
    assert json.loads(raw)["data"]["ticket"]["id"] == 10001
    assert _valid(raw, headers["X-Helios-Signature"], WEBHOOK_SECRET)
    mock.set_faults({"forged_webhook": True})
    raw, headers = mock.webhook("ticket.created", mock.tickets[0])
    assert not _valid(raw, headers["X-Helios-Signature"], WEBHOOK_SECRET)


async def test_mock_helpdesk_sends_webhooks(mock: MockHelpdesk) -> None:
    received: list[httpx.Request] = []

    def receiver(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(receiver)) as client:
        await mock.send_webhook(client, "https://receiver.test/hook", "ticket.updated", mock.tickets[1], 1234)
    assert received[0].headers["X-Helios-Signature"].startswith("t=1234,v1=")
    assert json.loads(received[0].content)["type"] == "ticket.updated"
