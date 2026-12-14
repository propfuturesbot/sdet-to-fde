"""Least privilege, checked: compare what an IAM policy grants with what the service actually calls.

It is a set-difference problem. *Missing* = needed - granted (the service will get AccessDenied). *Extra* =
granted - needed (access nobody uses: an attacker who gets the service's credentials gets it too). With plain
names both are hash-set differences, O(N + G). IAM wildcards (`s3:Get*`, `arn:...:bucket/*`) turn "is it in
the set" into "does a pattern match", so each needed call is matched against each grant: O(N x G) pattern
matches. Fine for policies of tens of statements; bucket grants by service prefix if it ever is not.

What the service needs is measured, not guessed: `ApiCallRecorder` hooks boto3 and writes down every call
(as an IAM action and resource) while the service's own tests run.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

# API operation -> IAM action, where the two differ. Everything else is `<service>:<Operation>`.
IAM_ACTION: dict[tuple[str, str], str] = {
    ("s3", "ListObjectsV2"): "s3:ListBucket",
    ("s3", "ListObjects"): "s3:ListBucket",
    ("s3", "HeadBucket"): "s3:ListBucket",
    ("s3", "HeadObject"): "s3:GetObject",
}


@dataclass(frozen=True, order=True)
class Grant:
    action: str
    resource: str

    def covers(self, needed: Grant) -> bool:
        """IAM rules: actions match case-insensitively, resources case-sensitively; `*`, `?` are wildcards."""
        return fnmatchcase(needed.action.lower(), self.action.lower()) and fnmatchcase(
            needed.resource, self.resource
        )


@dataclass(frozen=True)
class PolicyReport:
    missing: list[Grant]
    extra: list[Grant]
    wildcards: list[Grant]
    unsupported: list[str] = field(default_factory=list)
    """Statements this checker does not reason about (Deny, NotAction, NotResource, Condition): read them."""

    @property
    def ok(self) -> bool:
        return not (self.missing or self.extra or self.wildcards or self.unsupported)


def _as_list(value: Any) -> list[Any]:
    """IAM allows a single value or a list almost everywhere."""
    return value if isinstance(value, list) else [value]


def granted(policy: Mapping[str, Any]) -> tuple[set[Grant], list[str]]:
    """Every (action, resource) pair an Allow statement grants, plus the statements we cannot check."""
    grants: set[Grant] = set()
    unsupported: list[str] = []
    for i, statement in enumerate(_as_list(policy["Statement"])):
        sid = statement.get("Sid", f"#{i}")
        odd = {"NotAction", "NotResource", "Condition"} & statement.keys()
        if statement.get("Effect") != "Allow" or odd:
            unsupported.append(f"{sid}: {statement.get('Effect')} {sorted(odd)}".strip())
            continue
        for action in _as_list(statement["Action"]):
            for resource in _as_list(statement["Resource"]):
                grants.add(Grant(action, resource))
    return grants, unsupported


def is_wildcard(grant: Grant) -> bool:
    """`*` in an action (`s3:*`, `s3:Get*`) or a resource that is everything (`*`, `arn:aws:s3:::*`)."""
    return "*" in grant.action or grant.resource == "*" or grant.resource.endswith(":::*")


def analyse_policy(policy: Mapping[str, Any], needed: Iterable[Grant]) -> PolicyReport:
    grants, unsupported = granted(policy)
    needs = set(needed)
    exact_missing = needs - grants  # O(N): the fast path, plain names
    missing = sorted(n for n in exact_missing if not any(g.covers(n) for g in grants))  # O(N x G) worst case
    extra = sorted(g for g in grants if not any(g.covers(n) for n in needs))
    wildcards = sorted(g for g in grants if is_wildcard(g))
    return PolicyReport(missing, extra, wildcards, unsupported)


def load_needed(path: Path) -> list[Grant]:
    """A JSON list of {"action": ..., "resource": ...}, e.g. written by `ApiCallRecorder.dump`."""
    return [Grant(item["action"], item["resource"]) for item in json.loads(path.read_text())]


@dataclass
class ApiCallRecorder:
    """Attach to boto3 clients; every API call is recorded as the IAM (action, resource) it needs.

    `account_id` fills ARNs that S3 leaves out; for moto it is the fixed 123456789012.
    """

    account_id: str = "123456789012"
    calls: set[Grant] = field(default_factory=set)

    def attach(self, client: Any) -> Any:
        region = client.meta.region_name

        def record(params: Mapping[str, Any], model: Any, **_: Any) -> None:
            service = model.service_model.signing_name
            action = IAM_ACTION.get((service, model.name), f"{service}:{model.name}")
            self.calls.add(Grant(action, self._resource(service, region, params)))

        client.meta.events.register("provide-client-params", record)
        return client

    def _resource(self, service: str, region: str, params: Mapping[str, Any]) -> str:
        if service == "s3" and "Bucket" in params:
            key = f"/{params['Key']}" if "Key" in params else ""
            return f"arn:aws:s3:::{params['Bucket']}{key}"
        if service == "logs" and "logGroupName" in params:
            stream = f":log-stream:{params['logStreamName']}" if "logStreamName" in params else ""
            return f"arn:aws:logs:{region}:{self.account_id}:log-group:{params['logGroupName']}{stream}"
        return "*"

    def dump(self) -> list[dict[str, str]]:
        return [{"action": g.action, "resource": g.resource} for g in sorted(self.calls)]
