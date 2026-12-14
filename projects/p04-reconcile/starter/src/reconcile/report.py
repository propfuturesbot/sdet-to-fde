"""The deliverable (lesson 4.38): every finding with its evidence (counts, example rows, the rule applied), as
Markdown for people and JSON for machines (a later run, a dashboard, the data checker's drift snapshot)."""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict
from typing import Any

from reconcile.db import Row
from reconcile.reconcile import (
    DUPLICATE_CUSTOMERS,
    MATCH_RULE,
    TIMEZONE_DRIFT,
    Difference,
    Reconciliation,
)

EXAMPLES = 5


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(str(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def _rows_table(rows: list[Row]) -> str:
    return _table(list(rows[0]), [list(r.values()) for r in rows]) if rows else "_no rows_"


def _differences_table(diffs: list[Difference], hints: list[str] | None = None) -> str:
    headers = ["account / customer", "day", "helpdesk", "billing", "kind"]
    rows: list[list[Any]] = [[d.key, d.day, d.helpdesk, d.billing, d.kind] for d in diffs]
    if hints is not None:
        headers.append("hint")
        rows = [row + [h] for row, h in zip(rows, hints, strict=True)]
    return _table(headers, rows)


def to_markdown(r: Reconciliation) -> str:
    t = r.totals
    explained_by = Counter(c for e in r.explained for c in e.causes)
    kinds = Counter(d.kind for d in r.raw_differences)
    unlinked = ", ".join(c["id"] for c in r.unlinked_customers)
    verdict = (
        "**Every difference is explained.**"
        if not r.unexplained
        else f"**{len(r.unexplained)} differences are not explained yet.**"
    )
    out = [
        "# Reconciliation: helpdesk tickets vs billing usage",
        "",
        f"- Helpdesk: {r.helpdesk_source}",
        f"- Billing (source of truth for what is charged): {r.billing_source}",
        "",
        "## Summary",
        "",
        _table(
            ["measure", "value"],
            [
                ["tickets in the helpdesk", t.helpdesk],
                ["tickets billed", t.billing],
                ["gap in the totals", t.helpdesk - t.billing],
                ["accounts whose totals differ", len(t.account_gaps)],
                ["(account, day) rows that differ at first sight", len(r.raw_differences)],
                ["... explained by time-zone drift", explained_by[TIMEZONE_DRIFT]],
                ["... explained by duplicate customers", explained_by[DUPLICATE_CUSTOMERS]],
                ["unexplained differences", len(r.unexplained)],
            ],
        ),
        "",
        verdict,
        "",
        "## Step 1: compare the totals",
        "",
        f"The helpdesk has {t.helpdesk} tickets and billing charged for {t.billing}. "
        "Equal grand totals can still hide gaps that cancel out, so the totals are also compared "
        "per account (billing customers mapped to helpdesk accounts, duplicates merged).",
        "",
        _table(["account / customer", "helpdesk", "billing"], [list(g) for g in t.account_gaps])
        if t.account_gaps
        else "Every account's total matches.",
        "",
        "## Step 2: rows on one side only",
        "",
        "The first comparison counts helpdesk tickets per account per UTC day and takes billing's "
        f"customer links as they are. It finds {len(r.raw_differences)} (account, day) rows that differ: "
        + (", ".join(f"{n} {k}" for k, n in sorted(kinds.items())) or "none")
        + ".",
        "",
        _differences_table(r.raw_differences[:10]) if r.raw_differences else "",
        "",
        "## Step 3: explain every difference",
        "",
        "### Finding 1: time-zone drift",
        "",
        "Rule: billing counts a ticket on the calendar day of the account's own time zone; "
        "the helpdesk stores UTC. Each ticket's `created_at` is converted to the account's local day "
        "before counting.",
        "",
        f"- Tickets counted on a different day than their UTC day: {len(r.moved_tickets)}",
        f"- First-sight differences this explains: {explained_by[TIMEZONE_DRIFT]}",
        "",
        _table(
            ["ticket", "account", "created_at (UTC)", "time zone", "UTC day", "counted on"],
            [list(m) for m in r.moved_tickets[:EXAMPLES]],
        )
        if r.moved_tickets
        else "Not applied: no ticket is counted on its local day.",
        "",
        "### Finding 2: one customer, two ids",
        "",
        f"Rule: {MATCH_RULE}. Matched customers are counted under the helpdesk account.",
        "",
        f"- Billing customers with no helpdesk link: {len(r.unlinked_customers)}",
        f"- Merged by the rule: {len(r.duplicate_matches)}",
        f"- First-sight differences this explains: {explained_by[DUPLICATE_CUSTOMERS]}",
        "",
    ]
    if r.duplicate_matches:
        out += [
            _table(
                [
                    "billing id",
                    "billing name",
                    "helpdesk account",
                    "helpdesk name",
                    "normalised name",
                    "time zone",
                ],
                [list(asdict(m).values()) for m in r.duplicate_matches],
            ),
            "",
        ]
        for m in r.duplicate_matches:
            out += [
                f"Evidence for {m.customer_id} = {m.account_id}: billing rows under the second id, and the "
                "account's tickets in the helpdesk.",
                "",
                _rows_table(r.examples[m.customer_id]),
                "",
                _rows_table(r.examples[m.account_id]),
                "",
            ]
    else:
        out += ["Not applied: no billing customer was merged.", ""]

    out += ["### Remaining differences", ""]
    if r.unexplained:
        out.append(_differences_table([u.difference for u in r.unexplained], [u.hint for u in r.unexplained]))
    else:
        out.append("None. After both rules, every (account, day) count agrees with billing.")
    out += [
        "",
        "## Data checks",
        "",
        f"- Tickets whose account does not exist: {len(r.orphan_tickets)}",
        f"- Billing customers with no helpdesk link: {unlinked or 'none'}",
        "",
    ]
    return "\n".join(out)


def to_json(r: Reconciliation) -> dict[str, Any]:
    def diff(d: Difference) -> dict[str, Any]:
        return {**d._asdict(), "kind": d.kind}

    return {
        "sources": {"helpdesk": r.helpdesk_source, "billing": r.billing_source},
        "totals": {
            "helpdesk": r.totals.helpdesk,
            "billing": r.totals.billing,
            "account_gaps": [g._asdict() for g in r.totals.account_gaps],
        },
        "raw_differences": [diff(d) for d in r.raw_differences],
        "explained": [{**diff(e.difference), "causes": e.causes} for e in r.explained],
        "unexplained": [{**diff(u.difference), "hint": u.hint} for u in r.unexplained],
        "rules": {
            TIMEZONE_DRIFT: "count each ticket on the account's local day",
            DUPLICATE_CUSTOMERS: MATCH_RULE,
        },
        "duplicate_matches": [asdict(m) for m in r.duplicate_matches],
        "moved_tickets": [m._asdict() for m in r.moved_tickets],
        "orphan_tickets": r.orphan_tickets,
        "unlinked_customers": r.unlinked_customers,
    }
