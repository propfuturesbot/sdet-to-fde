"""python -m deploy_check smoke | permissions | egress | secrets | image | dockerfile

    smoke URL [--version V]          alive (and the right version), ready, working
    permissions POLICY NEEDED        an IAM policy vs the calls the service makes: missing, extra, wildcards
    egress LOG --allow FILE          the egress proxy's log: denied attempts, hosts let through unapproved
    secrets [ROOT] [--allow GLOB]    the repository: secret files, secret-shaped values (regex + entropy)
    image TARBALL                    a `docker save` tarball: config, history, every layer (deleted files too)
    dockerfile PATH                  secrets in ARG/ENV/COPY, and running as root

Every command exits 1 when it finds a problem, so each one can gate a pipeline step.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.table import Table

from deploy_check.egress import AllowList, check_proxy_log
from deploy_check.image import check_dockerfile, scan_image_tar
from deploy_check.permissions import Grant, analyse_policy, load_needed
from deploy_check.secrets import Finding, scan_repo
from deploy_check.smoke import DEFAULT_QUESTION, run_smoke

app = typer.Typer(
    add_completion=False, help="Verify a deploy: service, permissions, outbound calls, secrets."
)
console = Console()


def _verdict(ok: bool) -> None:
    console.print("[bold green]PASS[/]" if ok else "[bold red]FAIL[/]")
    if not ok:
        raise typer.Exit(1)


def _print_findings(title: str, findings: list[Finding]) -> None:
    table = Table(title=f"{title}: {len(findings)} finding(s)")
    for column in ("where", "line", "rule", "preview", "note"):
        table.add_column(column)
    for f in findings:
        table.add_row(f.source, str(f.line or ""), f.rule, f.preview, f.note)
    console.print(table)


@app.command()
def smoke(
    url: str,
    version: Annotated[str | None, typer.Option(help="fail unless this version is running")] = None,
    question: str = DEFAULT_QUESTION,
    timeout: float = 60.0,
) -> None:
    """Alive, ready, working: stops at the first failure."""
    # Long read timeout: a local model can take tens of seconds to answer the "working" question.
    with httpx.Client(base_url=url, timeout=httpx.Timeout(120.0, connect=5.0)) as client:
        results = run_smoke(client, version, question, timeout)
    for r in results:
        console.print(f"{'ok  ' if r.ok else 'FAIL'} {r.name:8} {r.detail}")
    _verdict(len(results) == 3 and all(r.ok for r in results))


def _grants(title: str, grants: list[Grant]) -> None:
    if grants:
        console.print(f"[bold]{title}[/]")
        for g in grants:
            console.print(f"  {g.action:28} {g.resource}")


@app.command()
def permissions(policy: Path, needed: Path) -> None:
    """Compare an IAM policy with the (action, resource) pairs the service was recorded using."""
    report = analyse_policy(json.loads(policy.read_text()), load_needed(needed))
    _grants("Missing (the service will get AccessDenied):", report.missing)
    _grants("Extra (granted, never used):", report.extra)
    _grants("Wildcards:", report.wildcards)
    for statement in report.unsupported:
        console.print(f"[bold]Review by hand:[/] {statement}")
    _verdict(report.ok)


@app.command()
def egress(
    log: Annotated[Path, typer.Argument(help="the proxy log, or - for stdin")],
    allow: Annotated[Path, typer.Option(help="the approved hosts, one per line")],
) -> None:
    """Every host the service tried to reach through the egress proxy, against the approved list."""
    lines = sys.stdin.read().splitlines() if str(log) == "-" else log.read_text().splitlines()
    report = check_proxy_log(lines, AllowList.parse(allow.read_text().splitlines()))
    table = Table(title="Outbound calls")
    for column in ("host:port", "decision", "requests"):
        table.add_column(column)
    for target, count in sorted(report.allowed.items()):
        table.add_row(
            target, "allowed" + (" [red](not approved)[/]" if target in report.off_list else ""), str(count)
        )
    for target, count in sorted(report.denied.items()):
        table.add_row(target, "[red]denied[/]", str(count))
    console.print(table)
    _verdict(report.ok)


@app.command()
def secrets(
    root: Annotated[Path, typer.Argument()] = Path("."),
    allow: Annotated[list[str] | None, typer.Option(help="glob of paths to skip")] = None,
) -> None:
    """Scan a repository: secret files and secret-shaped values (a secret name AND a random-looking value)."""
    findings = scan_repo(root, tuple(allow or ()))
    _print_findings("Secrets", findings)
    _verdict(not findings)


@app.command()
def image(tarball: Path) -> None:
    """Scan a `docker save` tarball: the config, the build history and every layer."""
    report = scan_image_tar(tarball)
    _print_findings(f"{report.image} ({report.layers} layers)", report.findings)
    _verdict(report.ok)


@app.command()
def dockerfile(path: Path) -> None:
    """Build-time secrets (ARG/ENV/COPY) and running as root."""
    findings = check_dockerfile(path.read_text(), str(path))
    _print_findings("Dockerfile", findings)
    _verdict(not findings)
