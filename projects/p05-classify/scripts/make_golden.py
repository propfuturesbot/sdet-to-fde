"""Write data/golden.jsonl: 50 seeded tickets picked deterministically, plus hand-written hard cases.

    uv run python projects/p05-classify/scripts/make_golden.py data/generated/helpdesk.db

The expected label is the topic the seed generated the ticket from (its first tag), so nobody "guessed" a
label; the hard cases are labelled by hand and tagged "hard" so their score can be read separately.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "golden.jsonl"
# language -> {topic: tickets}: 32 English, 6 Spanish, 4 each in German, French and Portuguese = 50.
# The seed writes non-English tickets on three topics only (login, billing, refund).
PLAN: dict[str, dict[str, int]] = {
    "en": dict.fromkeys(["login", "sso", "billing", "refund", "integration", "bug", "data", "howto"], 4),
    "es": {"login": 2, "billing": 2, "refund": 2},
    "de": {"login": 2, "billing": 1, "refund": 1},
    "fr": {"login": 1, "billing": 2, "refund": 1},
    "pt": {"login": 1, "billing": 1, "refund": 2},
}
HARD = [
    (
        "it",
        "login",
        "Non riesco ad accedere",
        "Ciao,\n\nHo reimpostato la password e ora non riesco più ad accedere al mio account.\n\nGrazie",
    ),
    (
        "en",
        "refund",
        "Question about my invoice",
        "Hi team,\n\nWe cancelled order ord_100321 last week. Please send the money back to our card."
        "\n\nThanks",
    ),
    (
        "en",
        "sso",
        "Can't log in",
        "Hi team,\n\nSince we moved to Okta single sign-on every agent gets an invalid audience error."
        "\n\nThanks",
    ),
    (
        "en",
        "billing",
        "Charged twice",
        "Hi team,\n\nMy card 4111 1111 1111 1111 was charged twice for the Team plan. Call me on "
        "+1-202-555-0143 or write to jane.doe@example.org.\n\nThanks",
    ),
    (
        "es",
        "data",
        "Exportar todos los tickets",
        "Hola,\n\nNecesitamos exportar todos nuestros tickets a CSV para una auditoría.\n\nGracias",
    ),
    (
        "de",
        "howto",
        "Neuen Agenten hinzufügen",
        "Hallo,\n\nWie füge ich einen neuen Agenten zu meinem Team hinzu?\n\nDanke",
    ),
    (
        "fr",
        "bug",
        "La liste des tickets ne charge pas",
        "Bonjour,\n\nDepuis hier la liste des tickets reste blanche dans Safari.\n\nMerci",
    ),
]


def spread(rows: list[sqlite3.Row], k: int) -> list[sqlite3.Row]:
    """k rows evenly spaced through the id-ordered list, so the picks span the whole 120 days."""
    return [rows[i * len(rows) // k] for i in range(k)]


def case(ticket: dict[str, object], expected: str, tags: list[str]) -> dict[str, object]:
    return {"id": f"t{ticket['id']}", "input": ticket, "expected": expected, "tags": tags}


def main(db_path: Path) -> None:
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    lines = []
    for language, topics in PLAN.items():
        for topic, k in topics.items():
            rows = db.execute(
                "SELECT id, account_id, subject, body FROM tickets"
                " WHERE language = ? AND json_extract(tags, '$[0]') = ? ORDER BY id",
                (language, topic),
            ).fetchall()
            lines += [case(dict(row), topic, [language, topic]) for row in spread(rows, k)]
    for n, (language, topic, subject, body) in enumerate(HARD, start=1):
        ticket = {"id": 90000 + n, "account_id": "acc_0001", "subject": subject, "body": body}
        lines.append(case(ticket, topic, [language, topic, "hard"]))
    OUT.write_text("".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines), encoding="utf-8")
    print(f"{len(lines)} cases written to {OUT}")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "data/generated/helpdesk.db"))
