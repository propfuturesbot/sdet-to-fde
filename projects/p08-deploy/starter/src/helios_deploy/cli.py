"""python -m helios_deploy <command>

In the image (the customer's environment):
    serve                         the assistant on :8080 (config from the environment)
    publish ROOT [--create]       upload ROOT/{articles,files,internal} to the bucket (--create: the bucket
                                  and log group too, for the local moto path)
    proxy                         the egress proxy on :3128, allowing EGRESS_ALLOW (host:port, comma list)
    relay --to HOST:PORT          the load balancer: forward :8080 to the private service

On the deployer's machine:
    release deploy TAG | rollback | status       versioned deploys with verification and automatic rollback
    aws policy | up | down                        the optional AWS path (real AWS only with --confirm)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from collections.abc import Awaitable
from pathlib import Path
from typing import Any

import boto3

from helios_deploy.release import ComposeRunner, Ledger, ReleaseError, deploy, harness_verifier, rollback

PROJECT = Path(__file__).resolve().parents[3]
DEPLOY = PROJECT / "deploy"


def serve(host: str, port: int) -> None:
    import uvicorn

    from helios_deploy.config import Settings
    from helios_deploy.service import build_runtime, create_app

    logging.basicConfig(level=logging.WARNING, format="%(message)s")  # libraries: warnings only
    logging.getLogger("helios_deploy").setLevel(logging.INFO)
    settings = Settings.from_env()  # fail now, with every missing variable named, not at the first request
    uvicorn.run(create_app(lambda: build_runtime(settings)), host=host, port=port, access_log=False)


def publish(root: Path, create: bool) -> None:
    from helios_deploy.config import Settings
    from helios_deploy.service import with_retries
    from helios_deploy.storage import S3DocumentStore, aws_client

    settings = Settings.from_env()
    s3, logs = aws_client("s3", settings.region), aws_client("logs", settings.region)
    if create:
        with_retries(lambda: _ensure_local_infra(s3, logs, settings.bucket, settings.log_group))
    count = S3DocumentStore(s3, settings.bucket).upload_tree(root)
    print(json.dumps({"event": "published", "bucket": settings.bucket, "objects": count}))


def _ensure_local_infra(s3: Any, logs: Any, bucket: str, log_group: str) -> None:
    """What `aws up` creates on real AWS, the minimum for moto. Idempotent, so the one-shot can re-run."""
    from botocore.exceptions import ClientError

    for call in (
        lambda: s3.create_bucket(Bucket=bucket),
        lambda: logs.create_log_group(logGroupName=log_group),
    ):
        try:
            call()
        except ClientError as error:
            if error.response["Error"]["Code"] not in {
                "BucketAlreadyOwnedByYou",
                "ResourceAlreadyExistsException",
            }:
                raise


def proxy(port: int) -> None:
    from helios_deploy.egress_proxy import parse_allow, serve_proxy

    allow = parse_allow(os.environ.get("EGRESS_ALLOW", "").split(","))
    asyncio.run(_run(serve_proxy("0.0.0.0", port, allow)))


def relay(port: int, to: str) -> None:
    from helios_deploy.egress_proxy import Target, serve_relay

    host, _, upstream_port = to.rpartition(":")
    asyncio.run(_run(serve_relay("0.0.0.0", port, Target(host, int(upstream_port)))))


async def _run(starting: Awaitable[asyncio.Server]) -> None:
    async with await starting as server:
        await server.serve_forever()


def release(args: argparse.Namespace) -> None:
    try:
        _release(args, Ledger(Path(args.ledger)), ComposeRunner(Path(args.compose_file)))
    except ReleaseError as error:
        raise SystemExit(f"release: {error}") from None


def _release(args: argparse.Namespace, ledger: Ledger, runner: ComposeRunner) -> None:
    if args.action == "status":
        print(
            json.dumps(
                {"running": ledger.running(), "good": ledger.good_stack(), "burned": sorted(ledger.burned())}
            )
        )
    elif args.action == "rollback":
        print(json.dumps({"rolled_back_to": rollback(ledger, runner)}))
    else:
        verify = harness_verifier(args.url, runner, Path(args.allow))
        outcome = deploy(args.tag, ledger, runner, verify)
        print(
            json.dumps(
                {
                    "tag": outcome.tag,
                    "verified": outcome.verified,
                    "running": outcome.running,
                    "problems": outcome.problems,
                }
            )
        )
        if not outcome.verified:
            raise SystemExit(1)


def aws(args: argparse.Namespace) -> None:
    from helios_deploy.aws import Plan, down, render_policy, up

    session = boto3.Session(region_name=args.region)
    if args.action == "policy":
        print(
            json.dumps(
                render_policy(Path(args.policy), args.bucket, args.log_group, args.region, args.account),
                indent=2,
            )
        )
        return
    if not args.confirm and not os.environ.get("AWS_ENDPOINT_URL"):
        # Nothing has called AWS yet: without --confirm (or a local endpoint) no request leaves the machine.
        raise SystemExit("this talks to real AWS: check `aws sts get-caller-identity`, then add --confirm")
    plan = Plan(_whoami(session), args.region, args.budget_email or "")
    if args.action == "up":
        if not args.budget_email:
            raise SystemExit("--budget-email is required: the budget alarm is created first")
        policy = render_policy(Path(args.policy), plan.bucket, plan.log_group, plan.region, plan.account_id)
        print(json.dumps({"created": up(session, plan, policy), "bucket": plan.bucket}))
    else:
        print(json.dumps({"deleted": down(session, plan)}))


def _whoami(session: boto3.Session) -> str:
    account: str = session.client("sts").get_caller_identity()["Account"]
    return account


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="helios_deploy", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("serve")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8080)
    p = commands.add_parser("publish")
    p.add_argument("root", type=Path)
    p.add_argument("--create", action="store_true")
    p = commands.add_parser("proxy")
    p.add_argument("--port", type=int, default=3128)
    p = commands.add_parser("relay")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--to", required=True)

    p = commands.add_parser("release")
    p.add_argument("action", choices=["deploy", "rollback", "status"])
    p.add_argument("tag", nargs="?")
    p.add_argument("--url", default="http://127.0.0.1:8080")
    p.add_argument("--compose-file", default=str(DEPLOY / "compose.yaml"))
    p.add_argument("--allow", default=str(DEPLOY / "egress-allow.txt"))
    p.add_argument("--ledger", default=str(PROJECT / ".deploy" / "releases.json"))

    p = commands.add_parser("aws")
    p.add_argument("action", choices=["policy", "up", "down"])
    p.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    p.add_argument("--policy", default=str(DEPLOY / "iam-policy.json"))
    p.add_argument("--budget-email")
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--account", default="123456789012", help="policy: the account id to fill in")
    p.add_argument("--bucket", default="helios-assistant-docs", help="policy: the bucket to fill in")
    p.add_argument("--log-group", default="/helios/assistant", help="policy: the log group to fill in")

    args = parser.parse_args(argv)
    if args.command == "serve":
        serve(args.host, args.port)
    elif args.command == "publish":
        publish(args.root, args.create)
    elif args.command == "proxy":
        proxy(args.port)
    elif args.command == "relay":
        relay(args.port, args.to)
    elif args.command == "release":
        if args.action == "deploy" and not args.tag:
            parser.error("release deploy needs a TAG")
        release(args)
    else:
        aws(args)
