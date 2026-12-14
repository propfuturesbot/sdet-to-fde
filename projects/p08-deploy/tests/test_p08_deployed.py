"""The whole service as deployed, offline: documents published to S3 (moto), the service started from them
with the recorded model, a real question asked. The same run records every AWS call the service makes, to
check the IAM policy against, and guards every socket, to prove no forbidden call is made."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import boto3
import pytest
from deploy_check import AllowList, ApiCallRecorder, OutboundGuard, analyse_policy
from deploy_check.permissions import load_needed
from fastapi.testclient import TestClient
from helios_deploy import service
from helios_deploy.aws import render_policy
from helios_deploy.config import Settings
from helios_deploy.storage import S3DocumentStore
from moto import mock_aws
from p08_paths import P06, PROJECT

BUCKET, LOG_GROUP = "helios-assistant-docs", "/helios/assistant"
ALLOW = AllowList.parse((PROJECT / "deploy" / "egress-allow.txt").read_text().splitlines())


@dataclass
class Deployed:
    answer: dict[str, Any]
    ready: dict[str, Any]
    recorder: ApiCallRecorder
    guard: OutboundGuard
    log_events: list[dict[str, Any]]


@pytest.fixture(scope="module")
def deployed(docs_root: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[Deployed]:
    with pytest.MonkeyPatch.context() as mp, mock_aws():
        for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
            mp.setenv(name, "testing")
        mp.delenv("AWS_ENDPOINT_URL", raising=False)
        # The deployer: bucket, log group, documents (with its own credentials, not recorded).
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        boto3.client("logs", region_name="us-east-1").create_log_group(logGroupName=LOG_GROUP)
        S3DocumentStore(s3, BUCKET).upload_tree(docs_root)

        # The service: every client it makes is recorded.
        recorder = ApiCallRecorder()
        mp.setattr(
            service,
            "aws_client",
            lambda name, region: recorder.attach(boto3.client(name, region_name=region)),
        )
        settings = Settings(
            bucket=BUCKET,
            log_group=LOG_GROUP,
            version="1.0.0",
            llm_mode="replay",
            data_dir=P06 / "data",
            docs_dir=tmp_path_factory.mktemp("docs"),
        )
        guard = OutboundGuard(ALLOW)
        with guard.active(), TestClient(service.create_app(lambda: service.build_runtime(settings))) as c:
            ready = c.get("/readyz").json()
            answer = c.post("/ask", json={"question": "How long is a Helios API access token valid?"}).json()
        stream = boto3.client("logs", region_name="us-east-1").describe_log_streams(logGroupName=LOG_GROUP)
        name = stream["logStreams"][0]["logStreamName"]
        events = boto3.client("logs", region_name="us-east-1").get_log_events(
            logGroupName=LOG_GROUP, logStreamName=name
        )
        yield Deployed(answer, ready, recorder, guard, [json.loads(e["message"]) for e in events["events"]])


def test_documents_come_from_the_bucket_and_the_answer_is_cited(deployed: Deployed) -> None:
    assert deployed.ready == {"ready": True, "checks": {"storage": True, "documents": True}}
    assert "900 seconds" in deployed.answer["answer"]
    assert [c["slug"] for c in deployed.answer["citations"]] == ["api-getting-started"]


def test_the_answer_is_logged_to_cloudwatch_without_the_question(deployed: Deployed) -> None:
    [event] = deployed.log_events
    assert event["event"] == "ask" and event["cited"] == ["api-getting-started"]
    assert "token" not in json.dumps(event).lower()


def test_the_service_makes_exactly_the_aws_calls_its_policy_allows(deployed: Deployed) -> None:
    """Least privilege, measured: the recorded calls against deploy/app-actions.json and the IAM policy."""
    declared = load_needed(PROJECT / "deploy" / "app-actions.json")
    as_policy = {
        "Statement": [{"Effect": "Allow", "Action": g.action, "Resource": g.resource} for g in declared]
    }
    coverage = analyse_policy(as_policy, deployed.recorder.calls)
    assert coverage.missing == [] and coverage.extra == [], "update deploy/app-actions.json"

    policy = render_policy(
        PROJECT / "deploy" / "iam-policy.json", BUCKET, LOG_GROUP, "us-east-1", "123456789012"
    )
    report = analyse_policy(policy, deployed.recorder.calls)
    assert report.ok, report


@pytest.mark.catches("forbidden-public-call")
def test_start_up_and_answering_reach_no_host_outside_the_allow_list(deployed: Deployed) -> None:
    assert deployed.guard.blocked == []
