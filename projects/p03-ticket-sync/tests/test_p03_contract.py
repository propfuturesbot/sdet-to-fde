"""Contract checks: the requests we send have the shape Helios documents, and Helios's answers still have
the shape our model expects. When either side changes, one of these fails and names the field."""

from __future__ import annotations

import json
from datetime import UTC, datetime

import httpx
from fastapi import FastAPI
from mock_helpdesk import CLIENT_ID, CLIENT_SECRET, make_tickets
from ticket_sync.models import Ticket

HELIOS_CREDENTIALS = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}


async def test_p03_token_request_is_client_credentials(make_client, fake_api) -> None:
    fake_api.responses = [httpx.Response(200, json={"tickets": [], "next_cursor": None})]
    await make_client(fake_api.transport).list_tickets_page()
    (request,) = fake_api.token_requests
    assert request.method == "POST"
    assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert dict(httpx.QueryParams(request.content.decode())) == {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }


async def test_p03_list_request_shape(make_client, fake_api) -> None:
    fake_api.responses = [httpx.Response(200, json={"tickets": [], "next_cursor": None})]
    since = datetime(2026, 11, 1, 12, 30, tzinfo=UTC)
    await make_client(fake_api.transport).list_tickets_page(cursor="abc", updated_since=since)
    (request,) = fake_api.requests
    assert (request.method, request.url.path) == ("GET", "/api/v2/tickets")
    assert request.headers["Authorization"] == "Bearer tok1"
    expected = {"limit": "50", "cursor": "abc", "updated_since": "2026-11-01T12:30:00Z"}
    assert dict(request.url.params) == expected


async def test_p03_create_request_shape(make_client, fake_api) -> None:
    body = {"account_id": "acc_0001", "subject": "Hi", "body": "Hello", "requester_email": "a@example.test"}
    fake_api.responses = [httpx.Response(201, json=make_tickets(1)[0])]
    await make_client(fake_api.transport).create_ticket(body)
    (request,) = fake_api.requests
    assert (request.method, request.url.path) == ("POST", "/api/v2/tickets")
    assert request.headers["Content-Type"] == "application/json"
    assert json.loads(request.content) == body


async def test_p03_helios_responses_match_the_model(helios: FastAPI) -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=helios), base_url="http://h.test") as http:
        token = (await http.post("/oauth/token", data=HELIOS_CREDENTIALS)).json()
        assert set(token) == {"access_token", "token_type", "expires_in"}
        auth = {"Authorization": f"Bearer {token['access_token']}"}
        body = (await http.get("/api/v2/tickets", params={"limit": 100}, headers=auth)).json()
        missing = (await http.get("/api/v2/tickets/1", headers=auth)).json()
    assert set(body) == {"tickets", "next_cursor"}
    for raw in body["tickets"]:
        assert set(raw) == set(Ticket.model_fields), "Helios added or removed a ticket field"
        assert Ticket.model_validate(raw).to_api() == raw  # we store exactly what Helios sends
    assert set(missing["error"]) == {"code", "message"}
