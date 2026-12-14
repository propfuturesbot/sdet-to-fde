"""What the service and the CLI share: tag (router + semantic cache), summarise, and run a whole backlog.

Results written to disk keep the summary as the model wrote it, with placeholders: a results file gets copied,
attached and shared, so it holds no personal data. Only what is shown to an agent is restored.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

from llmkit import ChatClient
from ticket_ai.cache import SemanticCache
from ticket_ai.classify import ticket_text
from ticket_ai.redact import redact
from ticket_ai.routing import Routed, Router
from ticket_ai.summarize import Summary, stream_summary, summarize
from ticket_ai.tickets import Ticket

log = logging.getLogger(__name__)


@dataclass
class TicketAI:
    router: Router
    summarizer: ChatClient
    semantic_cache: SemanticCache[Routed] | None = None

    def tag(self, ticket: Ticket) -> Routed:
        if self.semantic_cache is None:
            return self.router.classify(ticket)
        key_text = redact(ticket_text(ticket))  # the cache never holds raw personal data
        cached = self.semantic_cache.get(ticket.account_id, key_text)
        if cached is not None:
            log.info("tag ticket=%s served from the semantic cache", ticket.id)
            return Routed(cached.tag, "cache", escalated=False, reason="", calls=())
        routed = self.router.classify(ticket)
        self.semantic_cache.put(ticket.account_id, key_text, routed)
        return routed

    def summarize(self, ticket: Ticket) -> Summary:
        return summarize(self.summarizer, ticket)

    def stream_summary(self, ticket: Ticket) -> Iterator[str]:
        return stream_summary(self.summarizer, ticket)


def result_row(ticket: Ticket, routed: Routed, summary: Summary) -> dict[str, object]:
    calls = [*routed.calls, summary.result]
    return {
        "id": ticket.id,
        "account_id": ticket.account_id,
        **routed.tag.model_dump(),
        "model": routed.model,
        "escalated": routed.escalated,
        "reason": routed.reason,
        "summary": summary.redacted,
        "input_tokens": sum(c.input_tokens for c in calls),
        "output_tokens": sum(c.output_tokens for c in calls),
        "latency_ms": round(sum(c.latency_ms for c in calls), 1),
    }


def run_backlog(ai: TicketAI, tickets: Iterable[Ticket], out: Path) -> int:
    """Tag and summarise every ticket into a JSONL file, one line per ticket, written as it goes (a crash
    keeps what was done). Returns the number of tickets written."""
    out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out.open("w", encoding="utf-8") as f:
        for ticket in tickets:
            row = result_row(ticket, ai.tag(ticket), ai.summarize(ticket))
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            count += 1
            log.info("backlog ticket=%s label=%s model=%s", ticket.id, row["label"], row["model"])
    return count
