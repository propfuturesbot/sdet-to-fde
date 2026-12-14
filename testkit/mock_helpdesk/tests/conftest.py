"""Fixtures for the mock helpdesk's own tests: the app, an in-process HTTP client, a fake clock."""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from mock_helpdesk import CLIENT_ID, CLIENT_SECRET, FakeClock, MockHelpdesk, create_app  # noqa: E402


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def app(clock: FakeClock) -> FastAPI:
    return create_app(clock=clock.time, sleep=clock.sleep)


@pytest.fixture
def mock(app: FastAPI) -> MockHelpdesk:
    return app.state.mock  # type: ignore[no-any-return]


@pytest.fixture
async def http(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://mock.test"
    ) as client:
        yield client


@pytest.fixture
async def auth(http: httpx.AsyncClient) -> dict[str, str]:
    token = (
        await http.post("/oauth/token", data={"client_id": CLIENT_ID, "client_secret": CLIENT_SECRET})
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
