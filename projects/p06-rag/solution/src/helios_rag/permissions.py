"""Who may see which document. Applied as a retrieval filter, so a chunk the asker may not see is never a
candidate: it cannot reach the prompt, the answer or the source list. Filtering the answer afterwards would be
too late (the model has already read the text and may paraphrase it)."""

from __future__ import annotations

from helios_rag.index import Filters
from helios_rag.parse import INTERNAL, PUBLIC

ROLES: dict[str, frozenset[str]] = {
    "customer": frozenset({PUBLIC}),
    "agent": frozenset({PUBLIC, INTERNAL}),
}


def audience_filter(role: str) -> Filters:
    """The audiences a role may read. An unknown role gets public documents only: fail closed."""
    return {"audience": ROLES.get(role, frozenset({PUBLIC}))}
