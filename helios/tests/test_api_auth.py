"""OAuth client credentials, the auth dependency and token expiry."""

from __future__ import annotations

import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

CLIENT = {"client_id": "helios-demo-client", "client_secret": "demo-secret-not-real-0001"}


class Clock:
    def __init__(self, t: float = 1_800_000_000.0) -> None:
        self.t = t

    def __call__(self) -> float:
        return self.t


def test_token_with_form_body(client: TestClient) -> None:
    r = client.post("/oauth/token", data={"grant_type": "client_credentials", **CLIENT})
    assert r.status_code == 200
    body = r.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900
    assert body["access_token"].startswith("hel_")


def test_token_with_json_body_and_basic_auth(client: TestClient) -> None:
    assert client.post("/oauth/token", json=CLIENT).status_code == 200
    basic = base64.b64encode(f"{CLIENT['client_id']}:{CLIENT['client_secret']}".encode()).decode()
    r = client.post(
        "/oauth/token", data={"grant_type": "client_credentials"}, headers={"Authorization": f"Basic {basic}"}
    )
    assert r.status_code == 200


def test_bad_credentials_401(client: TestClient) -> None:
    r = client.post("/oauth/token", data={**CLIENT, "client_secret": "wrong"})
    assert r.status_code == 401
    assert r.json() == {"error": {"code": "invalid_client", "message": "Unknown client or wrong secret"}}
    assert client.post("/oauth/token", data={"client_id": "nobody", "client_secret": "x"}).status_code == 401


def test_bad_grant_type_and_missing_fields(client: TestClient) -> None:
    r = client.post("/oauth/token", data={**CLIENT, "grant_type": "password"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "unsupported_grant_type"
    r = client.post("/oauth/token", data={"client_id": "helios-demo-client"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_request"


def test_api_requires_bearer_token(client: TestClient) -> None:
    r = client.get("/api/v2/accounts")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "missing_token"
    r = client.get("/api/v2/accounts", headers={"Authorization": "Bearer nope"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_token"


def test_good_token_works(client: TestClient) -> None:
    token = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    r = client.get("/api/v2/accounts", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    assert len(r.json()["accounts"]) == 60


def test_token_expires_with_fault_ttl(app: FastAPI, client: TestClient) -> None:
    clock = Clock()
    app.state.api.clock = clock
    app.state.faults.update({"token_ttl_seconds": 5})
    r = client.post("/oauth/token", data=CLIENT)
    assert r.json()["expires_in"] == 5
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    clock.t += 4
    assert client.get("/api/v2/accounts/acc_0001", headers=headers).status_code == 200
    clock.t += 1
    r = client.get("/api/v2/accounts/acc_0001", headers=headers)
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "token_expired"
    assert "WWW-Authenticate" in r.headers
    # A fresh token works again.
    fresh = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    assert (
        client.get("/api/v2/accounts/acc_0001", headers={"Authorization": f"Bearer {fresh}"}).status_code
        == 200
    )


def test_token_ttl_from_settings(app: FastAPI, client: TestClient) -> None:
    app.state.settings.token_ttl = 30
    assert client.post("/oauth/token", data=CLIENT).json()["expires_in"] == 30


def test_unauthorized_fault(app: FastAPI, client: TestClient) -> None:
    token = client.post("/oauth/token", data=CLIENT).json()["access_token"]
    app.state.faults.update({"unauthorized": True})
    r = client.get("/api/v2/accounts", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"
    app.state.faults.reset()
    assert client.get("/api/v2/accounts", headers={"Authorization": f"Bearer {token}"}).status_code == 200
