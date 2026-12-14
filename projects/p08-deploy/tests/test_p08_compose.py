"""The customer's rules, read from the compose file: what can reach the app, and what the app can reach."""

from __future__ import annotations

from typing import Any

import pytest
import yaml
from deploy_check import AllowList, scan_text
from p08_paths import PROJECT

COMPOSE_TEXT = (PROJECT / "deploy" / "compose.yaml").read_text()
COMPOSE: dict[str, Any] = yaml.safe_load(COMPOSE_TEXT)
SERVICES: dict[str, Any] = COMPOSE["services"]
OURS = ["publish-docs", "egress-proxy", "app", "ingress"]


def networks(service: str) -> set[str]:
    return set(SERVICES[service].get("networks", []))


def test_the_private_network_has_no_route_out() -> None:
    assert COMPOSE["networks"]["internal"] == {"internal": True}


def test_only_the_proxy_has_a_way_out_and_only_the_load_balancer_a_way_in() -> None:
    assert networks("app") == networks("moto") == networks("publish-docs") == {"internal"}
    assert [s for s in SERVICES if "egress" in networks(s)] == ["egress-proxy"]
    assert [s for s in SERVICES if "edge" in networks(s)] == ["ingress"]
    assert [s for s in SERVICES if "ports" in SERVICES[s]] == ["ingress"]
    assert all(port.startswith("127.0.0.1:") for port in SERVICES["ingress"]["ports"])


@pytest.mark.parametrize("service", OURS)
def test_every_container_is_hardened(service: str) -> None:
    spec = SERVICES[service]
    assert spec["read_only"] is True and spec["cap_drop"] == ["ALL"]
    assert "no-new-privileges:true" in spec["security_opt"] and spec["pull_policy"] == "never"


def test_the_app_sends_everything_outbound_through_the_proxy() -> None:
    env = SERVICES["app"]["environment"]
    assert env["HTTPS_PROXY"] == env["HTTP_PROXY"] == "http://egress-proxy:3128"
    assert env["NO_PROXY"].split(",")[0] == "moto"  # their AWS, reached privately


def test_the_proxy_allows_exactly_the_approved_hosts() -> None:
    approved = AllowList.parse((PROJECT / "deploy" / "egress-allow.txt").read_text().splitlines())
    configured = SERVICES["egress-proxy"]["environment"]["EGRESS_ALLOW"].split(",")
    assert AllowList.parse(configured) == approved


def test_the_model_key_arrives_as_a_secret_file_not_a_value() -> None:
    app = SERVICES["app"]
    assert (
        app["secrets"] == ["llm_api_key"]
        and app["environment"]["LLM_API_KEY_FILE"] == "/run/secrets/llm_api_key"
    )
    assert "LLM_API_KEY" not in app["environment"]
    assert COMPOSE["secrets"]["llm_api_key"] == {"file": "${P08_LLM_KEY_FILE:-./llm_api_key.example}"}
    assert (PROJECT / "deploy" / "llm_api_key.example").read_text() == "local\n"  # a placeholder, not a key
    assert scan_text(COMPOSE_TEXT, "compose.yaml") == []
