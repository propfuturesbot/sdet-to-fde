"""Least privilege as set differences: missing = needed - granted, extra = granted - needed."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import boto3
import pytest
from deploy_check.permissions import ApiCallRecorder, Grant, analyse_policy, load_needed
from moto import mock_aws

BUCKET = "arn:aws:s3:::docs"
NEEDED = [Grant("s3:ListBucket", BUCKET), Grant("s3:GetObject", f"{BUCKET}/articles/a.html")]


def policy(*statements: dict[str, Any]) -> dict[str, Any]:
    return {"Version": "2012-10-17", "Statement": list(statements)}


def allow(actions: str | list[str], resources: str | list[str]) -> dict[str, Any]:
    return {"Effect": "Allow", "Action": actions, "Resource": resources}


def test_a_tight_policy_passes() -> None:
    report = analyse_policy(
        policy(allow("s3:ListBucket", BUCKET), allow("s3:GetObject", f"{BUCKET}/*")), NEEDED
    )
    assert report.ok, report


def test_missing_and_extra_are_the_two_set_differences() -> None:
    report = analyse_policy(
        policy(allow(["s3:ListBucket", "s3:PutObject"], BUCKET)),
        NEEDED,
    )
    assert report.missing == [Grant("s3:GetObject", f"{BUCKET}/articles/a.html")]
    assert report.extra == [Grant("s3:PutObject", BUCKET)]


def test_wildcards_cover_everything_and_are_flagged() -> None:
    report = analyse_policy(policy(allow("s3:*", "*")), NEEDED)
    assert report.missing == []
    assert report.wildcards == [Grant("s3:*", "*")]
    assert not report.ok


def test_actions_match_case_insensitively_resources_do_not() -> None:
    report = analyse_policy(
        policy(allow("S3:LISTBUCKET", BUCKET), allow("s3:GetObject", "arn:aws:s3:::DOCS/*")), NEEDED
    )
    assert report.missing == [Grant("s3:GetObject", f"{BUCKET}/articles/a.html")]


def test_statements_it_cannot_reason_about_are_listed_for_review() -> None:
    deny = {"Sid": "NoDelete", "Effect": "Deny", "Action": "s3:DeleteObject", "Resource": "*"}
    report = analyse_policy(policy(allow("s3:ListBucket", BUCKET), deny), NEEDED[:1])
    assert report.unsupported == ["NoDelete: Deny []"]


@pytest.fixture
def aws(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        yield


def test_the_recorder_turns_boto3_calls_into_iam_actions(aws: None, tmp_path: Path) -> None:
    recorder = ApiCallRecorder()
    s3 = recorder.attach(boto3.client("s3"))
    logs = recorder.attach(boto3.client("logs"))
    s3.create_bucket(Bucket="docs")
    s3.put_object(Bucket="docs", Key="articles/a.html", Body=b"<p>hi</p>")
    s3.list_objects_v2(Bucket="docs")
    s3.get_object(Bucket="docs", Key="articles/a.html")
    logs.create_log_group(logGroupName="/app")
    logs.create_log_stream(logGroupName="/app", logStreamName="one")
    group = "arn:aws:logs:us-east-1:123456789012:log-group:/app"
    assert recorder.dump() == [
        {"action": "logs:CreateLogGroup", "resource": group},
        {"action": "logs:CreateLogStream", "resource": f"{group}:log-stream:one"},
        {"action": "s3:CreateBucket", "resource": BUCKET},
        {"action": "s3:GetObject", "resource": f"{BUCKET}/articles/a.html"},
        {"action": "s3:ListBucket", "resource": BUCKET},  # ListObjectsV2 is authorised as s3:ListBucket
        {"action": "s3:PutObject", "resource": f"{BUCKET}/articles/a.html"},
    ]
    path = tmp_path / "needed.json"
    path.write_text(json.dumps(recorder.dump()))
    assert set(load_needed(path)) == recorder.calls
