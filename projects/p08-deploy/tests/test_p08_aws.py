"""The optional AWS path, run against moto only: budget first, private storage, least privilege, teardown."""

from __future__ import annotations

import json

import boto3
import pytest
from helios_deploy.aws import Plan, down, render_policy, up
from helios_deploy.cli import main
from p08_paths import PROJECT


@pytest.fixture
def plan() -> Plan:
    return Plan(account_id="123456789012", region="eu-west-1", budget_email="alerts@example.com")


def policy(plan: Plan) -> dict[str, object]:
    return render_policy(
        PROJECT / "deploy" / "iam-policy.json", plan.bucket, plan.log_group, plan.region, plan.account_id
    )


def test_up_creates_a_budget_private_storage_short_logs_and_a_least_privilege_role(
    aws: None, plan: Plan
) -> None:
    session = boto3.Session()
    created = up(session, plan, policy(plan))
    assert created[0] == "budget helios-assistant-monthly"  # the alarm exists before anything that costs

    budgets = session.client("budgets", region_name="us-east-1")
    budget = budgets.describe_budget(AccountId=plan.account_id, BudgetName=plan.budget)["Budget"]
    assert budget["BudgetLimit"] == {"Amount": "5", "Unit": "USD"}
    [notification] = budgets.describe_notifications_for_budget(
        AccountId=plan.account_id, BudgetName=plan.budget
    )["Notifications"]
    assert notification["Threshold"] == 80.0

    s3 = session.client("s3", region_name=plan.region)
    block = s3.get_public_access_block(Bucket=plan.bucket)["PublicAccessBlockConfiguration"]
    assert all(block.values())
    rules = s3.get_bucket_encryption(Bucket=plan.bucket)["ServerSideEncryptionConfiguration"]["Rules"]
    assert rules[0]["ApplyServerSideEncryptionByDefault"]["SSEAlgorithm"] == "AES256"

    [group] = session.client("logs", region_name=plan.region).describe_log_groups()["logGroups"]
    assert group["retentionInDays"] == 7

    role_policy = session.client("iam").get_role_policy(RoleName=plan.role, PolicyName="least-privilege")
    statement = role_policy["PolicyDocument"]["Statement"]
    assert {
        a for s in statement for a in ([s["Action"]] if isinstance(s["Action"], str) else s["Action"])
    } == {
        "s3:ListBucket",
        "s3:GetObject",
        "logs:CreateLogStream",
        "logs:PutLogEvents",
    }


def test_down_removes_everything_and_is_safe_to_run_twice(aws: None, plan: Plan) -> None:
    session = boto3.Session()
    up(session, plan, policy(plan))
    s3 = session.client("s3", region_name=plan.region)
    s3.put_object(Bucket=plan.bucket, Key="articles/a.html", Body=b"x")  # a bucket must be emptied first
    assert len(down(session, plan)) == 5
    assert down(session, plan) == []
    assert s3.list_buckets()["Buckets"] == []
    assert (
        session.client("budgets", region_name="us-east-1")
        .describe_budgets(AccountId=plan.account_id)
        .get("Budgets", [])
        == []
    )


def test_the_rendered_policy_names_no_wildcard_resource(plan: Plan) -> None:
    text = json.dumps(policy(plan))
    assert "${" not in text and '"Resource": "*"' not in text and plan.bucket in text


def test_the_cli_refuses_real_aws_without_confirm(aws_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    called: list[str] = []
    monkeypatch.setattr(boto3.Session, "client", lambda *a, **k: called.append("client"))
    with pytest.raises(SystemExit, match="add --confirm"):
        main(["aws", "down"])
    assert called == []  # not even an STS call left the machine


def test_the_cli_runs_up_and_down_against_moto(aws: None, capsys: pytest.CaptureFixture[str]) -> None:
    main(["aws", "up", "--confirm", "--budget-email", "alerts@example.com"])
    created = json.loads(capsys.readouterr().out)
    assert created["bucket"] == "helios-assistant-docs-123456789012-us-east-1"
    main(["aws", "down", "--confirm"])
    assert len(json.loads(capsys.readouterr().out)["deleted"]) == 5
