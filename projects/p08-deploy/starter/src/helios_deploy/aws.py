"""The optional AWS path: the same storage and logs in a real (free tier) account, with a budget alarm
first and a one-command teardown (lessons 8.9-8.12, 8.22).

What it creates, all tagged `project=helios-assistant`:

1. a budget with an e-mail alert at 80% of a small monthly limit, *before* anything that can cost money;
2. a private S3 bucket (public access blocked, encrypted) for the documents;
3. a CloudWatch log group with a 7-day retention (logs kept forever are a cost that only grows);
4. an IAM role with the least-privilege policy from `deploy/iam-policy.json`, for the service to assume.

The container itself keeps running locally (or wherever the customer runs containers): compute is where free
tiers end. `down` deletes everything `up` made, in reverse order, and is safe to run twice (idempotent: a
missing resource is already in the state we want). The tests run all of it against moto only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from string import Template
from typing import Any

from botocore.exceptions import ClientError

PROJECT_TAG = {"Key": "project", "Value": "helios-assistant"}
NOT_FOUND = {"NoSuchBucket", "ResourceNotFoundException", "NoSuchEntity", "NotFoundException"}


@dataclass(frozen=True)
class Plan:
    account_id: str
    region: str
    budget_email: str
    budget_usd: int = 5
    log_group: str = "/helios/assistant"
    role: str = "helios-assistant"
    budget: str = "helios-assistant-monthly"

    @property
    def bucket(self) -> str:
        """Bucket names are global across every AWS account, so the account and region go in the name."""
        return f"helios-assistant-docs-{self.account_id}-{self.region}"


def render_policy(
    template: Path, bucket: str, log_group: str, region: str, account_id: str
) -> dict[str, Any]:
    text = Template(template.read_text()).substitute(
        Bucket=bucket, LogGroup=log_group, Region=region, AccountId=account_id
    )
    policy: dict[str, Any] = json.loads(text)
    return policy


def trust_policy(account_id: str) -> dict[str, Any]:
    """Who may assume the role: principals of this account that IAM allows to (the student's own user)."""
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"AWS": f"arn:aws:iam::{account_id}:root"},
                "Action": "sts:AssumeRole",
            }
        ],
    }


def up(session: Any, plan: Plan, policy: dict[str, Any]) -> list[str]:
    """Create everything, budget first. Returns what was created, for the deployment note."""
    budgets = session.client("budgets", region_name="us-east-1")  # a global service, served from us-east-1
    budgets.create_budget(
        AccountId=plan.account_id,
        Budget={
            "BudgetName": plan.budget,
            "BudgetLimit": {"Amount": str(plan.budget_usd), "Unit": "USD"},
            "TimeUnit": "MONTHLY",
            "BudgetType": "COST",
        },
        NotificationsWithSubscribers=[
            {
                "Notification": {
                    "NotificationType": "ACTUAL",
                    "ComparisonOperator": "GREATER_THAN",
                    "Threshold": 80.0,
                    "ThresholdType": "PERCENTAGE",
                },
                "Subscribers": [{"SubscriptionType": "EMAIL", "Address": plan.budget_email}],
            }
        ],
    )

    s3 = session.client("s3", region_name=plan.region)
    location = (
        {}
        if plan.region == "us-east-1"
        else {"CreateBucketConfiguration": {"LocationConstraint": plan.region}}
    )
    s3.create_bucket(Bucket=plan.bucket, **location)
    s3.put_public_access_block(
        Bucket=plan.bucket,
        PublicAccessBlockConfiguration={
            "BlockPublicAcls": True,
            "IgnorePublicAcls": True,
            "BlockPublicPolicy": True,
            "RestrictPublicBuckets": True,
        },
    )
    s3.put_bucket_encryption(
        Bucket=plan.bucket,
        ServerSideEncryptionConfiguration={
            "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}}]
        },
    )
    s3.put_bucket_tagging(Bucket=plan.bucket, Tagging={"TagSet": [PROJECT_TAG]})

    logs = session.client("logs", region_name=plan.region)
    logs.create_log_group(logGroupName=plan.log_group, tags={PROJECT_TAG["Key"]: PROJECT_TAG["Value"]})
    logs.put_retention_policy(logGroupName=plan.log_group, retentionInDays=7)

    iam = session.client("iam")
    iam.create_role(
        RoleName=plan.role,
        AssumeRolePolicyDocument=json.dumps(trust_policy(plan.account_id)),
        Tags=[PROJECT_TAG],
    )
    iam.put_role_policy(RoleName=plan.role, PolicyName="least-privilege", PolicyDocument=json.dumps(policy))
    return [
        f"budget {plan.budget}",
        f"s3://{plan.bucket}",
        f"log group {plan.log_group}",
        f"role {plan.role}",
    ]


def down(session: Any, plan: Plan) -> list[str]:
    """Delete in reverse order; the budget goes last, so it watches until the end."""
    removed: list[str] = []
    iam = session.client("iam")
    if _gone(lambda: iam.delete_role_policy(RoleName=plan.role, PolicyName="least-privilege")):
        removed.append("role policy")
    if _gone(lambda: iam.delete_role(RoleName=plan.role)):
        removed.append(f"role {plan.role}")
    logs = session.client("logs", region_name=plan.region)
    if _gone(lambda: logs.delete_log_group(logGroupName=plan.log_group)):
        removed.append(f"log group {plan.log_group}")
    s3 = session.client("s3", region_name=plan.region)
    if _gone(lambda: _empty_and_delete_bucket(s3, plan.bucket)):
        removed.append(f"s3://{plan.bucket}")
    budgets = session.client("budgets", region_name="us-east-1")
    if _gone(lambda: budgets.delete_budget(AccountId=plan.account_id, BudgetName=plan.budget)):
        removed.append(f"budget {plan.budget}")
    return removed


def _empty_and_delete_bucket(s3: Any, bucket: str) -> None:
    """A bucket must be empty before it can be deleted: every object version and delete marker too."""
    for page in s3.get_paginator("list_object_versions").paginate(Bucket=bucket):
        doomed = [
            {"Key": v["Key"], "VersionId": v["VersionId"]}
            for v in page.get("Versions", []) + page.get("DeleteMarkers", [])
        ]
        if doomed:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": doomed})
    s3.delete_bucket(Bucket=bucket)


def _gone(call: Any) -> bool:
    """Run a delete; True if it deleted something, False if it was already gone. Other errors propagate."""
    try:
        call()
    except ClientError as error:
        if error.response["Error"]["Code"] in NOT_FOUND:
            return False
        raise
    return True
