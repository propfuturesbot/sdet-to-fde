"""Project 3 fixtures: the tree under test, the mock helpdesk, the real Helios in-process, a fake clock.

Nothing here touches the network: every HTTP call goes through an httpx ASGI or mock transport, and every wait
goes through FakeClock.sleep, which moves time forward instead of sleeping.
"""

from __future__ import annotations

import shutil
import sys
from collections.abc import AsyncIterator, Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from _tree import use_tree
from fastapi import FastAPI

use_tree(__file__)
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "testkit" / "mock_helpdesk" / "src"))

from mock_helpdesk import CLIENT_ID, CLIENT_SECRET, FakeClock, MockHelpdesk  # noqa: E402
from mock_helpdesk import create_app as create_mock  # noqa: E402
from ticket_sync.client import HelpdeskClient, RetryPolicy  # noqa: E402
from ticket_sync.store import TicketStore  # noqa: E402

HELIOS_ID, HELIOS_SECRET = "helios-demo-client", "demo-secret-not-real-0001"
NO_JITTER = RetryPolicy(jitter=lambda: 0.5)

MakeClient = Callable[..., HelpdeskClient]


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store() -> Iterator[TicketStore]:
    store = TicketStore()
    yield store
    store.close()


@pytest.fixture
def mock_app(clock: FakeClock) -> FastAPI:
    return create_mock(clock=clock.time, sleep=clock.sleep)


@pytest.fixture
def mock(mock_app: FastAPI) -> MockHelpdesk:
    return mock_app.state.mock  # type: ignore[no-any-return]


@pytest.fixture
async def make_client(clock: FakeClock) -> AsyncIterator[MakeClient]:
    """make_client(app or transport, helios=False, **overrides): a HelpdeskClient on the fake clock."""
    clients: list[HelpdeskClient] = []

    def make(
        target: FastAPI | httpx.AsyncBaseTransport, *, helios: bool = False, **kw: Any
    ) -> HelpdeskClient:
        transport = httpx.ASGITransport(app=target) if isinstance(target, FastAPI) else target
        credentials = (HELIOS_ID, HELIOS_SECRET) if helios else (CLIENT_ID, CLIENT_SECRET)
        options = {"sleep": clock.sleep, "retry": NO_JITTER, "page_size": 50, **kw}
        client = HelpdeskClient("http://helpdesk.test", *credentials, transport=transport, **options)
        clients.append(client)
        return client

    yield make
    for client in clients:
        await client.aclose()


class FakeApi:
    """A faked Helios for unit tests (an httpx.MockTransport handler). It answers /oauth/token itself and
    every other request with the next item of `responses` (an httpx.Response, or an exception to raise)."""

    def __init__(self) -> None:
        self.responses: list[httpx.Response | Exception] = []
        self.requests: list[httpx.Request] = []
        self.token_requests: list[httpx.Request] = []
        self.expires_in = 900

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/oauth/token":
            self.token_requests.append(request)
            token = f"tok{len(self.token_requests)}"
            return httpx.Response(200, json={"access_token": token, "expires_in": self.expires_in})
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


@pytest.fixture
def fake_api() -> FakeApi:
    return FakeApi()


# ---------------------------------------------------------------- the real Helios, in-process


@pytest.fixture(scope="session")
def helios_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from helios.seed import build

    path = tmp_path_factory.mktemp("helios-seed")
    build(path)
    return path


@pytest.fixture
def helios(helios_template: Path, tmp_path: Path, clock: FakeClock) -> FastAPI:
    """A fresh Helios with the 2,500 seeded tickets, running on the fake clock."""
    from helios.main import create_app
    from helios.settings import Settings

    data = tmp_path / "helios"
    shutil.copytree(helios_template, data)
    app = create_app(Settings(data_dir=data))
    app.state.api.clock = clock.time
    app.state.api.retry_backoff = 0.0
    return app
