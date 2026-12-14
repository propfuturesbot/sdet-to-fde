"""The commands the image runs: publish (the deployer's one-shot) against moto."""

from __future__ import annotations

import json
from pathlib import Path

import boto3
import pytest
from helios_deploy.cli import main


def test_publish_creates_the_local_infrastructure_and_uploads(
    aws: None, docs_root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("ASSISTANT_BUCKET", "helios-assistant-docs")
    monkeypatch.setenv("ASSISTANT_LOG_GROUP", "/helios/assistant")
    main(["publish", str(docs_root), "--create"])
    main(["publish", str(docs_root), "--create"])  # a re-run of the one-shot is harmless
    published = json.loads(capsys.readouterr().out.splitlines()[-1])
    objects = boto3.client("s3", region_name="us-east-1").list_objects_v2(Bucket="helios-assistant-docs")[
        "KeyCount"
    ]
    assert published["objects"] == objects == len([p for p in docs_root.rglob("*") if p.is_file()])
    assert boto3.client("logs", region_name="us-east-1").describe_log_groups()["logGroups"][0][
        "logGroupName"
    ] == ("/helios/assistant")


def test_aws_policy_prints_the_rendered_policy(capsys: pytest.CaptureFixture[str]) -> None:
    main(["aws", "policy"])
    policy = json.loads(capsys.readouterr().out)
    assert policy["Statement"][0]["Resource"] == "arn:aws:s3:::helios-assistant-docs"


def test_release_deploy_needs_a_tag() -> None:
    with pytest.raises(SystemExit):
        main(["release", "deploy"])
