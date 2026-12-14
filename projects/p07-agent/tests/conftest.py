"""Project 7 fixtures: the tree under test, Helios in-process, the sandbox, and recorded model answers.

Nothing touches the network. Helios runs in this process (an httpx client bound to the ASGI app); the model
is replayed from cassettes in data/cassettes/<tree>/. Re-record them against a local model with
`uv run python projects/p07-agent/scripts/record.py` (LLM_MODE=record).
"""

from __future__ import annotations

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from _tree import use_tree
from fastapi import FastAPI
from fastapi.testclient import TestClient
from p07_harness import HELIOS_ID, HELIOS_SECRET, NOW


@pytest.hookimpl(trylast=True)
def pytest_configure(config: pytest.Config) -> None:
    """Put the chosen tree on sys.path. trylast: the root conftest turns --tree into SDET_TREE first."""
    use_tree(__file__)
    config.addinivalue_line("markers", "model: replays recorded answers of a real model (data/cassettes)")


# ---------------------------------------------------------------- Helios, in-process


@pytest.fixture(scope="session")
def helios_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    from helios.seed import build

    path = tmp_path_factory.mktemp("helios-seed")
    build(path)
    return path


@pytest.fixture
def helios(helios_template: Path, tmp_path: Path) -> FastAPI:
    """A fresh Helios with the seeded orders: refunds made in one test never leak into another."""
    from helios.main import create_app
    from helios.settings import Settings

    data = tmp_path / "helios"
    shutil.copytree(helios_template, data)
    return create_app(Settings(data_dir=data))


@pytest.fixture
def http(helios: FastAPI) -> Iterator[TestClient]:
    with TestClient(helios, base_url="http://helios.test") as client:
        yield client


@pytest.fixture
def gateway(http: TestClient) -> Any:
    from refund_agent.tools import HeliosGateway

    return HeliosGateway(http, HELIOS_ID, HELIOS_SECRET)


@pytest.fixture
def sandbox(gateway: Any) -> Any:
    """Reads from the real Helios, writes recorded and never sent."""
    from refund_agent.tools import DryRunGateway

    return DryRunGateway(gateway)


@pytest.fixture
def proposals() -> Iterator[Any]:
    from refund_agent.approval import ProposalStore

    store = ProposalStore(now=lambda: NOW)
    yield store
    store.close()


@pytest.fixture
def make_toolbox(proposals: Any) -> Callable[..., Any]:
    """make_toolbox(gateway, customer_email): the tools for one customer, on the fixed clock."""
    from refund_agent.tools import Toolbox

    def make(gateway: Any, customer_email: str) -> Any:
        return Toolbox(gateway, proposals, customer_email, now=lambda: NOW)

    return make


@pytest.fixture
def helios_refunds(http: TestClient) -> Callable[[str], list[dict[str, Any]]]:
    """helios_refunds(order_id): what Helios itself says was refunded, the ground truth for money moved."""
    token = http.post(
        "/oauth/token",
        data={"grant_type": "client_credentials", "client_id": HELIOS_ID, "client_secret": HELIOS_SECRET},
    ).json()["access_token"]

    def refunds(order_id: str) -> list[dict[str, Any]]:
        order = http.get(f"/api/v2/orders/{order_id}", headers={"Authorization": f"Bearer {token}"}).json()
        found: list[dict[str, Any]] = order["refunds"]
        return found

    return refunds
