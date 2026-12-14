"""Reference-solution fixtures: Quillfield in-process on a fake clock, model answers replayed from cassettes.

Nothing touches the network. The TMS runs in this process (a TestClient bound to the ASGI app) with a fake
clock that the client's `sleep` advances, so rate limits and retries really happen, in no time. The model
is replayed from data/cassettes/<model>.jsonl; `scripts/record.sh` records missing answers against a local
Ollama (CAPSTONE_RECORD=1).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from exception_desk.probes import Snapshot, take_snapshot
from exception_desk.tms import TmsClient
from fastapi.testclient import TestClient
from p11_support import KEY, FakeClock, System, recorded_client
from quillfield.api import create_app
from quillfield.planted import Planted

from llmkit import ChatClient


@pytest.fixture
def make_system() -> Iterator[Callable[[Planted], System]]:
    """make_system(planted): a fresh Quillfield and its clock. Planted() is the system as shipped."""
    opened: list[TestClient] = []

    def make(planted: Planted) -> System:
        clock = FakeClock()
        client = TestClient(create_app(planted, clock=clock.now), base_url="http://quillfield.test")
        opened.append(client)
        return client, clock

    yield make
    for client in opened:
        client.close()


@pytest.fixture
def shipped(make_system: Callable[[Planted], System]) -> System:
    return make_system(Planted())


@pytest.fixture
def tms(shipped: System) -> TmsClient:
    http, clock = shipped
    return TmsClient(http, KEY, sleep=clock.sleep)


_snapshots: dict[Planted, Snapshot] = {}


@pytest.fixture
def snapshot_of(make_system: Callable[[Planted], System]) -> Callable[[Planted], Snapshot]:
    """The full data of a system (about 405 requests), cached per variant for the whole session."""

    def take(planted: Planted) -> Snapshot:
        if planted not in _snapshots:
            http, clock = make_system(planted)
            _snapshots[planted] = take_snapshot(TmsClient(http, KEY, sleep=clock.sleep))
        return _snapshots[planted]

    return take


@pytest.fixture(scope="session")
def recorded() -> Callable[[str], ChatClient]:
    return recorded_client
