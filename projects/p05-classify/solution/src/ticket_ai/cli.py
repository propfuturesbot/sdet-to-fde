"""`python -m ticket_ai backlog` tags, summarises every ticket; `python -m ticket_ai serve` serves the API."""

from __future__ import annotations

import logging
from itertools import islice
from pathlib import Path
from typing import Annotated

import typer

from llmkit import HashingEmbedder
from ticket_ai.cache import CachingClient, SemanticCache
from ticket_ai.models import client_for, small_model, strong_model
from ticket_ai.pipeline import TicketAI, run_backlog
from ticket_ai.routing import Router
from ticket_ai.tickets import SqliteTickets

app = typer.Typer(add_completion=False, help="Tag and summarise Helios tickets with a local model.")
DEFAULT_DB = Path("data/generated/helpdesk.db")
DEFAULT_OUT = Path("results/backlog.jsonl")


@app.callback()
def main(verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False) -> None:
    level = logging.INFO if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def build() -> TicketAI:
    strong = CachingClient(client_for(strong_model()))
    router = Router(CachingClient(client_for(small_model())), strong)
    return TicketAI(router, strong, SemanticCache(HashingEmbedder(), threshold=0.97))


@app.command()
def backlog(
    db: Annotated[Path, typer.Option(help="Helios helpdesk.db")] = DEFAULT_DB,
    out: Annotated[Path, typer.Option(help="one JSON line per ticket")] = DEFAULT_OUT,
    limit: Annotated[int, typer.Option(help="stop after this many tickets (0 = all)")] = 0,
) -> None:
    """Classify and summarise the whole backlog into a JSONL file."""
    tickets = SqliteTickets(db).all()
    count = run_backlog(build(), islice(tickets, limit) if limit else tickets, out)
    typer.echo(f"{count} tickets written to {out}")


@app.command()
def serve(
    db: Annotated[Path, typer.Option(help="Helios helpdesk.db")] = DEFAULT_DB,
    host: str = "127.0.0.1",
    port: int = 8105,
) -> None:
    """Run the HTTP API (open /docs)."""
    import uvicorn

    from ticket_ai.service import create_app

    uvicorn.run(create_app(build(), SqliteTickets(db)), host=host, port=port)
