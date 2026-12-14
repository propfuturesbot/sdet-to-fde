"""`helios` command: seed the data, serve the app, flip fault switches."""

from __future__ import annotations

import json

import httpx
import typer
import uvicorn

from helios.seed import build
from helios.settings import get_settings

app = typer.Typer(help="Helios Support: the course's customer system", no_args_is_help=True)
faults_app = typer.Typer(help="Flip the seeded problems on a running Helios")
app.add_typer(faults_app, name="faults")


@app.command()
def seed() -> None:
    """Write the deterministic helpdesk and billing data."""
    settings = get_settings()
    counts = build(settings.data_dir, settings.seed)
    typer.echo(json.dumps(counts))


@app.command()
def serve(host: str = "127.0.0.1", port: int | None = None, reload: bool = False) -> None:
    """Run Helios (seeds first if there is no data yet)."""
    settings = get_settings()
    if not (settings.data_dir / "helpdesk.db").exists():
        build(settings.data_dir, settings.seed)
    uvicorn.run("helios.main:app", host=host, port=port or settings.port, reload=reload)


def _base() -> str:
    return f"http://127.0.0.1:{get_settings().port}"


@faults_app.command("list")
def faults_list() -> None:
    typer.echo(httpx.get(f"{_base()}/_admin/faults").text)


@faults_app.command("set")
def faults_set(pairs: list[str]) -> None:
    """helios faults set latency_ms=500 missing_page=true"""
    values = dict(p.split("=", 1) for p in pairs)
    typer.echo(httpx.post(f"{_base()}/_admin/faults", json=values).text)


@faults_app.command("reset")
def faults_reset() -> None:
    typer.echo(httpx.delete(f"{_base()}/_admin/faults").text)
