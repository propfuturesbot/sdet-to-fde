"""Reconcile the helpdesk's ticket counts with billing's, in three steps (lessons 4.26-4.32).

The pipeline has fixed stages, each a plain function: extract (run the SQL) -> transform (count tickets per
account per day) -> compare (step 1 totals, step 2 rows on one side only) -> explain (step 3). It only reads,
and every list it returns is sorted, so running it twice on the same data gives the same report: re-running
after a fix is always safe.

Source of truth: billing decides what a customer is charged, so billing's way of counting (the account's LOCAL
day, one billing customer per company) is the target. The helpdesk's counts are transformed to match it, never
the other way round, and every rule used to transform them is listed in the report as evidence.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import NamedTuple
from zoneinfo import ZoneInfo

from reconcile.db import Database, Row

TIMEZONE_DRIFT = "timezone-drift"
DUPLICATE_CUSTOMERS = "duplicate-customers"
MATCH_RULE = (
    "a billing customer with no helpdesk link is the helpdesk account with the same normalised name "
    "(case, punctuation and trailing ' Inc' ignored) AND the same time zone, when exactly one account matches"
)

Key = tuple[str, str]  # (helpdesk account id, or the billing customer id when unmapped; ISO day)
DayOf = Callable[[str, str], str]  # (created_at, timezone) -> ISO day


# --- days -----------------------------------------------------------------------------------------


def parse_utc(created_at: str) -> datetime:
    """The helpdesk stores UTC; SQLite gives it back as naive text, the API with a Z. Both mean UTC."""
    dt = datetime.fromisoformat(created_at)
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def utc_day(created_at: str, timezone: str) -> str:
    """The calendar day at Greenwich. Takes the time zone only to share DayOf's signature; it ignores it."""
    return parse_utc(created_at).date().isoformat()


def local_day(created_at: str, timezone: str) -> str:
    """The calendar day on the wall clock of the account's office. 23:45 UTC is tomorrow in Kolkata."""
    return parse_utc(created_at).astimezone(ZoneInfo(timezone)).date().isoformat()


def ticket_day(created_at: str, timezone: str) -> str:
    """The day a ticket counts on. Billing buckets usage by the account's local day, and billing is the source
    of truth, so the helpdesk must use the same day."""
    return local_day(created_at, timezone)


# --- duplicate customers --------------------------------------------------------------------------


@dataclass(frozen=True)
class DuplicateMatch:
    customer_id: str
    customer_name: str
    account_id: str
    account_name: str
    normalised_name: str
    timezone: str


def normalise_name(name: str) -> str:
    """A key two spellings of one company share: case, commas and full stops, extra spaces and any trailing
    'Inc' do not change who the company is."""
    words = name.casefold().replace(",", " ").replace(".", " ").split()
    while words and words[-1] == "inc":
        words.pop()
    return " ".join(words)


def find_duplicate_customers(customers: list[Row], accounts: list[Row]) -> list[DuplicateMatch]:
    """Billing customers with no helpdesk link that are a helpdesk account under a second id (MATCH_RULE).

    Exact matching on a normalised key through a dict is O(n + m) and its result is explainable in one line.
    Fuzzy matching (edit distance between every pair) would be O(n * m) and would guess. An ambiguous key (two
    accounts) is not merged: a wrong merge moves money, a missed one only leaves a visible difference.
    """
    by_key: dict[tuple[str, str], list[Row]] = defaultdict(list)
    for a in accounts:
        by_key[(normalise_name(a["name"]), a["timezone"])].append(a)

    matches = []
    for c in customers:
        if c["helpdesk_account_id"] is not None:
            continue
        key = (normalise_name(c["name"]), c["timezone"])
        candidates = by_key.get(key, [])
        if len(candidates) == 1:
            a = candidates[0]
            matches.append(DuplicateMatch(c["id"], c["name"], a["id"], a["name"], key[0], key[1]))
    return matches


def customer_to_account(customers: list[Row], matches: list[DuplicateMatch]) -> dict[str, str]:
    """Billing customer id -> helpdesk account id. Unlinked, unmatched customers map to themselves, so their
    usage stays visible as billing-only rows instead of disappearing."""
    mapping = {c["id"]: c["helpdesk_account_id"] or c["id"] for c in customers}
    mapping.update({m.customer_id: m.account_id for m in matches})
    return mapping


# --- counting and comparing -----------------------------------------------------------------------


def helpdesk_counts(tickets: list[Row], day_of: DayOf) -> Counter[Key]:
    """GROUP BY account, day, in Python: one pass, one dict, O(n)."""
    return Counter((t["account_id"], day_of(t["created_at"], t["timezone"])) for t in tickets)


def billing_counts(usage: list[Row], to_account: dict[str, str]) -> Counter[Key]:
    """Billing rows re-keyed by helpdesk account. The dict lookup is a hash join of usage with customers:
    O(n + m), where comparing every usage row with every customer (a nested-loop join) would be O(n * m)."""
    counts: Counter[Key] = Counter()
    for u in usage:
        customer: str = u["customer_id"]
        counts[(to_account.get(customer, customer), u["day"])] += u["tickets"]
    return counts


class Difference(NamedTuple):
    key: str
    day: str
    helpdesk: int
    billing: int

    @property
    def kind(self) -> str:
        if not self.billing:
            return "helpdesk only"
        if not self.helpdesk:
            return "billing only"
        return "count differs"


def compare(helpdesk: Counter[Key], billing: Counter[Key]) -> list[Difference]:
    """Step 2: every (account, day) whose counts differ. Keys in only one Counter are the set differences
    helpdesk.keys() - billing.keys() and the reverse (a Counter answers 0 for a missing key); keys in both
    with different values are count differences. Hash-set operations: O(n + m)."""
    keys = helpdesk.keys() | billing.keys()
    return [
        Difference(k, d, helpdesk[k, d], billing[k, d])
        for k, d in sorted(keys)
        if helpdesk[k, d] != billing[k, d]
    ]


def keys_of(differences: list[Difference]) -> set[Key]:
    return {(d.key, d.day) for d in differences}


# --- the result -----------------------------------------------------------------------------------


class AccountGap(NamedTuple):
    key: str
    helpdesk: int
    billing: int


@dataclass(frozen=True)
class Totals:
    helpdesk: int
    billing: int
    account_gaps: list[AccountGap]


class MovedTicket(NamedTuple):
    ticket_id: int
    account_id: str
    created_at: str
    timezone: str
    utc_day: str
    counted_on: str


class Explained(NamedTuple):
    difference: Difference
    causes: list[str]


class Unexplained(NamedTuple):
    difference: Difference
    hint: str


@dataclass(frozen=True)
class Reconciliation:
    helpdesk_source: str
    billing_source: str
    totals: Totals
    raw_differences: list[Difference]
    explained: list[Explained]
    unexplained: list[Unexplained]
    duplicate_matches: list[DuplicateMatch]
    moved_tickets: list[MovedTicket]
    orphan_tickets: list[Row]
    unlinked_customers: list[Row]
    examples: dict[str, list[Row]]


# --- the pipeline ---------------------------------------------------------------------------------


def compare_totals(helpdesk: Database, billing: Database, to_account: dict[str, str]) -> Totals:
    """Step 1: the gap in one number, then per account. Equal grand totals can hide gaps that cancel out."""
    per_account: Counter[str] = Counter(
        {r["account_id"]: r["tickets"] for r in helpdesk.query("helpdesk_tickets_per_account")}
    )
    billed: Counter[str] = Counter()
    for r in billing.query("billing_tickets_per_customer"):
        customer: str = r["customer_id"]
        billed[to_account.get(customer, customer)] += r["tickets"]
    gaps = [
        AccountGap(k, per_account[k], billed[k])
        for k in sorted(per_account.keys() | billed.keys())
        if per_account[k] != billed[k]
    ]
    return Totals(
        helpdesk=helpdesk.query("helpdesk_total")[0]["tickets"],
        billing=billing.query("billing_total")[0]["tickets"],
        account_gaps=gaps,
    )


def explain(
    raw: list[Difference], fixed: list[Difference], tz_only: list[Difference], dup_only: list[Difference]
) -> list[Explained]:
    """Step 3, part one: a raw difference is explained by the fix(es) that make it disappear. If neither fix
    alone removes it but both together do, both caused it."""
    fixed_keys, tz_keys, dup_keys = keys_of(fixed), keys_of(tz_only), keys_of(dup_only)
    explained = []
    for d in raw:
        key = (d.key, d.day)
        if key in fixed_keys:
            continue
        causes = [
            c for c, left in ((TIMEZONE_DRIFT, tz_keys), (DUPLICATE_CUSTOMERS, dup_keys)) if key not in left
        ]
        explained.append(Explained(d, causes or [TIMEZONE_DRIFT, DUPLICATE_CUSTOMERS]))
    return explained


def hint(d: Difference, unlinked: set[str], crossing: set[Key]) -> str:
    """Step 3, part two: what a remaining difference looks like, to point the investigation somewhere."""
    if d.key in unlinked:
        return "billing customer with no helpdesk link: is it a helpdesk account under a second id?"
    if (d.key, d.day) in crossing:
        return "tickets of this account fall on a different day in UTC than in its local time zone"
    return "no known cause: investigate the rows"


def reconcile(helpdesk: Database, billing: Database) -> Reconciliation:
    # Extract.
    accounts = helpdesk.query("helpdesk_accounts")
    tickets = helpdesk.query("helpdesk_ticket_times")
    customers = billing.query("billing_customers")
    usage = billing.query("billing_usage")
    unlinked = billing.query("billing_unlinked_customers")

    # Transform: the naive view (UTC days, links as billing has them) and the corrected one.
    utc_counts: Counter[Key] = Counter(
        {
            (r["account_id"], r["day"]): r["tickets"]
            for r in helpdesk.query("helpdesk_tickets_per_account_utc_day")
        }
    )
    day_counts = helpdesk_counts(tickets, ticket_day)
    matches = find_duplicate_customers(customers, accounts)
    linked = customer_to_account(customers, [])
    merged = customer_to_account(customers, matches)

    # Compare.
    raw = compare(utc_counts, billing_counts(usage, linked))
    fixed = compare(day_counts, billing_counts(usage, merged))
    tz_only = compare(day_counts, billing_counts(usage, linked))
    dup_only = compare(utc_counts, billing_counts(usage, merged))

    moved: list[MovedTicket] = []  # evidence for the time zone fix: tickets it counts on another day
    crossing: set[Key] = set()  # (account, day) pairs touched by a ticket whose UTC and local days differ
    for t in tickets:
        utc, local = utc_day(t["created_at"], t["timezone"]), local_day(t["created_at"], t["timezone"])
        counted = ticket_day(t["created_at"], t["timezone"])
        if counted != utc:
            moved.append(MovedTicket(t["id"], t["account_id"], t["created_at"], t["timezone"], utc, counted))
        if local != utc:
            crossing |= {(t["account_id"], utc), (t["account_id"], local)}
    unlinked_ids = {c["id"] for c in unlinked}

    examples: dict[str, list[Row]] = {}
    for m in matches:
        examples[m.customer_id] = billing.query(
            "billing_usage_for_customer", customer_id=m.customer_id, limit=3
        )
        examples[m.account_id] = helpdesk.query(
            "helpdesk_tickets_for_account", account_id=m.account_id, limit=3
        )

    return Reconciliation(
        helpdesk_source=helpdesk.label,
        billing_source=billing.label,
        totals=compare_totals(helpdesk, billing, merged),
        raw_differences=raw,
        explained=explain(raw, fixed, tz_only, dup_only),
        unexplained=[Unexplained(d, hint(d, unlinked_ids, crossing)) for d in fixed],
        duplicate_matches=matches,
        moved_tickets=moved,
        orphan_tickets=helpdesk.query("helpdesk_orphan_tickets"),
        unlinked_customers=unlinked,
        examples=examples,
    )
