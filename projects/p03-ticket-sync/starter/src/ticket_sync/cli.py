"""`python -m ticket_sync sync` runs one sync; `python -m ticket_sync serve` runs the service."""

from __future__ import annotations

import asyncio
import json
import logging

import typer

from ticket_sync.auth import AuthError
from ticket_sync.client import HelpdeskClient, HelpdeskError
from ticket_sync.config import Config
from ticket_sync.models import SchemaDriftError
from ticket_sync.store import TicketStore
from ticket_sync.sync import run_sync

app = typer.Typer(add_completion=False, help="Sync Helios tickets into a local store.")


@app.callback()
def main(verbose: bool = typer.Option(False, "--verbose", "-v")) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@app.command()
def sync(full: bool = typer.Option(False, help="ignore the watermark and read every ticket")) -> None:
    """Pull every ticket changed since the last run and upsert it."""
    config = Config.from_env()

    async def go() -> dict[str, object]:
        store = TicketStore(config.db_path)
        try:
            async with HelpdeskClient(
                config.helios_url, config.client_id, config.client_secret, page_size=config.page_size
            ) as client:
                return (await run_sync(client, store, full=full)).as_dict()
        finally:
            store.close()

    try:
        typer.echo(json.dumps(asyncio.run(go()), indent=2))
    except (AuthError, HelpdeskError, SchemaDriftError) as exc:
        typer.echo(f"sync failed: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command()
def serve(host: str = "127.0.0.1", port: int = 8100) -> None:
    """Run the service (GET /tickets, POST /sync, POST /webhooks/helios)."""
    import uvicorn

    from ticket_sync.service import app_from_env

    uvicorn.run(app_from_env(), host=host, port=port)
