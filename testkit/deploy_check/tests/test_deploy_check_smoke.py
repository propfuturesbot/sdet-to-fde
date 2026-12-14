"""The three smoke checks against small in-process services (TestClient is an httpx.Client)."""

from __future__ import annotations

from typing import Any

from deploy_check.smoke import run_smoke
from fastapi import FastAPI, Response
from fastapi.testclient import TestClient


def service(version: str = "1.0.0", ready: bool = True, answer: dict[str, Any] | None = None) -> TestClient:
    app = FastAPI()

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/version")
    def get_version() -> dict[str, str]:
        return {"version": version}

    @app.get("/readyz")
    def readyz(response: Response) -> dict[str, Any]:
        response.status_code = 200 if ready else 503
        return {"ready": ready, "checks": {"storage": ready}}

    @app.post("/ask")
    def ask() -> dict[str, Any]:
        return (
            answer
            if answer is not None
            else {"answer": "900 seconds [1].", "refused": False, "citations": [{"n": 1}]}
        )

    return TestClient(app)


def test_all_three_checks_pass() -> None:
    results = run_smoke(service(), expect_version="1.0.0")
    assert [(r.name, r.ok) for r in results] == [("alive", True), ("ready", True), ("working", True)]


def test_the_old_container_still_answering_fails_alive() -> None:
    [result] = run_smoke(service(version="0.9.0"), expect_version="1.0.0")
    assert not result.ok and "running version 0.9.0" in result.detail


def test_not_ready_stops_before_asking() -> None:
    results = run_smoke(service(ready=False))
    assert [(r.name, r.ok) for r in results] == [("alive", True), ("ready", False)]


def test_a_refusal_or_no_citations_is_not_working() -> None:
    results = run_smoke(service(answer={"answer": "I don't know.", "refused": True, "citations": []}))
    assert results[-1].name == "working" and not results[-1].ok


def test_a_service_that_never_comes_up_fails_after_the_backoff() -> None:
    app = FastAPI()  # no /healthz: 404 forever
    waits: list[float] = []
    [result] = run_smoke(TestClient(app), timeout_s=4, sleep=waits.append)
    assert not result.ok
    assert waits[:3] == [0.5, 1.0, 2.0]  # exponential backoff
