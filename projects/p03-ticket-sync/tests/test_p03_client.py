"""HelpdeskClient against a faked API (httpx.MockTransport): pages, retries, tokens, concurrency."""

from __future__ import annotations

import asyncio

import httpx
import pytest
from mock_helpdesk import FakeClock, make_tickets
from ticket_sync.auth import AuthError
from ticket_sync.client import HelpdeskError, RetryPolicy

TICKETS = make_tickets(5)


def page(tickets: list[dict], next_cursor: str | None = None) -> httpx.Response:
    return httpx.Response(200, json={"tickets": tickets, "next_cursor": next_cursor})


def error(status: int, code: str, **headers: str) -> httpx.Response:
    return httpx.Response(status, json={"error": {"code": code, "message": code}}, headers=headers)


async def ids(client) -> list[int]:
    return [t.id async for t in client.list_tickets()]


@pytest.mark.catches("last-page-dropped")
async def test_p03_reads_every_page_including_the_last(make_client, fake_api) -> None:
    fake_api.responses = [page(TICKETS[:2], "c1"), page(TICKETS[2:4], "c2"), page(TICKETS[4:])]
    client = make_client(fake_api.transport)
    assert await ids(client) == [10001, 10002, 10003, 10004, 10005]
    assert [r.url.params.get("cursor") for r in fake_api.requests] == [None, "c1", "c2"]


@pytest.mark.catches("last-page-dropped")
async def test_p03_a_single_page_listing_is_not_empty(make_client, fake_api) -> None:
    fake_api.responses = [page(TICKETS)]
    assert len(await ids(make_client(fake_api.transport))) == 5


async def test_p03_429_waits_for_retry_after(make_client, fake_api, clock: FakeClock) -> None:
    fake_api.responses = [error(429, "rate_limited", **{"Retry-After": "7"}), page(TICKETS[:1])]
    assert (await make_client(fake_api.transport).list_tickets_page()).tickets[0].id == 10001
    assert clock.sleeps == [7.0]


async def test_p03_503_backs_off_exponentially(make_client, fake_api, clock: FakeClock) -> None:
    fake_api.responses = [error(503, "service_unavailable")] * 3 + [page([])]
    await make_client(fake_api.transport).list_tickets_page()
    assert clock.sleeps == [0.375, 0.75, 1.5]  # 0.5, 1, 2 with the jitter pinned at the middle


def test_p03_retry_policy_jitter_bounds_and_cap() -> None:
    low, high = RetryPolicy(jitter=lambda: 0.0), RetryPolicy(jitter=lambda: 1.0)
    assert [low.backoff(n) for n in range(3)] == [0.25, 0.5, 1.0]
    assert [high.backoff(n) for n in range(3)] == [0.5, 1.0, 2.0]
    assert high.backoff(20) == 30.0
    assert high.delay(0, httpx.Response(429, headers={"Retry-After": "600"})) == 120.0


async def test_p03_network_errors_are_retried(make_client, fake_api, clock: FakeClock) -> None:
    fake_api.responses = [httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), page(TICKETS[:1])]
    assert len((await make_client(fake_api.transport).list_tickets_page()).tickets) == 1
    assert len(clock.sleeps) == 2


async def test_p03_gives_up_after_max_retries(make_client, fake_api) -> None:
    fake_api.responses = [error(503, "service_unavailable")] * 3
    client = make_client(fake_api.transport, retry=RetryPolicy(max_retries=2))
    with pytest.raises(HelpdeskError) as caught:
        await client.list_tickets_page()
    assert caught.value.status == 503 and len(fake_api.requests) == 3


async def test_p03_a_hanging_request_times_out(make_client) -> None:
    async def hang(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 900})
        await asyncio.sleep(3600)  # cancelled by the client's timeout after 10 ms
        raise AssertionError("unreachable")

    client = make_client(httpx.MockTransport(hang), timeout=0.01, retry=RetryPolicy(max_retries=1))
    with pytest.raises(HelpdeskError, match="network_error"):
        await client.get_ticket(10001)


async def test_p03_errors_that_retrying_cannot_fix_raise_at_once(make_client, fake_api) -> None:
    fake_api.responses = [error(404, "not_found")]
    with pytest.raises(HelpdeskError) as caught:
        await make_client(fake_api.transport).get_ticket(1)
    assert (caught.value.status, caught.value.code) == (404, "not_found")
    assert len(fake_api.requests) == 1


@pytest.mark.catches("token-expires-mid-sync")
async def test_p03_token_expired_fetches_a_new_token_and_retries_once(make_client, fake_api) -> None:
    fake_api.responses = [error(401, "token_expired"), page(TICKETS[:1])]
    await make_client(fake_api.transport).list_tickets_page()
    assert len(fake_api.token_requests) == 2
    assert [r.headers["Authorization"] for r in fake_api.requests] == ["Bearer tok1", "Bearer tok2"]


async def test_p03_token_expired_twice_in_a_row_is_an_auth_error(make_client, fake_api) -> None:
    fake_api.responses = [error(401, "token_expired"), error(401, "token_expired")]
    with pytest.raises(AuthError, match="token_expired"):
        await make_client(fake_api.transport).list_tickets_page()


async def test_p03_unauthorized_is_not_retried(make_client, fake_api) -> None:
    fake_api.responses = [error(401, "unauthorized")]
    with pytest.raises(AuthError, match="unauthorized"):
        await make_client(fake_api.transport).list_tickets_page()
    assert len(fake_api.requests) == 1


async def test_p03_the_token_is_cached(make_client, fake_api) -> None:
    fake_api.responses = [page([]), page([])]
    client = make_client(fake_api.transport)
    await client.list_tickets_page()
    await client.list_tickets_page()
    assert len(fake_api.token_requests) == 1


@pytest.mark.catches("token-expires-mid-sync")
async def test_p03_the_token_is_renewed_before_it_expires(make_client, fake_api, clock: FakeClock) -> None:
    fake_api.responses = [page([]), page([])]
    client = make_client(fake_api.transport, clock=clock.time)
    await client.list_tickets_page()
    clock.now += 880  # past expires_in (900) minus the 30 s margin
    await client.list_tickets_page()
    assert len(fake_api.token_requests) == 2


async def test_p03_create_ticket_is_not_retried_after_a_503(make_client, fake_api) -> None:
    fake_api.responses = [error(503, "service_unavailable")]
    with pytest.raises(HelpdeskError):
        await make_client(fake_api.transport).create_ticket({"subject": "x"})
    assert len(fake_api.requests) == 1


async def test_p03_create_ticket_is_retried_after_a_429(make_client, fake_api) -> None:
    fake_api.responses = [
        error(429, "rate_limited", **{"Retry-After": "1"}),
        httpx.Response(201, json=TICKETS[0]),
    ]
    assert (await make_client(fake_api.transport).create_ticket({"subject": "x"})).id == 10001


async def test_p03_concurrent_fetches_respect_the_limit(make_client) -> None:
    in_flight = peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        if request.url.path == "/oauth/token":
            return httpx.Response(200, json={"access_token": "t", "expires_in": 900})
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0)  # let the other requests start, if the semaphore allows them
        in_flight -= 1
        ticket_id = int(request.url.path.rsplit("/", 1)[1])
        return httpx.Response(200, json={**TICKETS[0], "id": ticket_id})

    client = make_client(httpx.MockTransport(handler), max_concurrency=3)
    tickets = await client.get_tickets(range(1, 11))
    assert [t.id for t in tickets] == list(range(1, 11))
    assert peak == 3
