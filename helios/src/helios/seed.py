"""Deterministic seed data for Helios. Same seed, same data, every run.

The world ends on a fixed date (SEED_END) rather than "now", so ids, counts and the seeded problems are stable
and lessons can name them.
"""

from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from faker import Faker
from sqlalchemy import Column, Date, Integer, MetaData, String, Table, create_engine
from sqlalchemy.orm import Session

from helios.db import Account, Base, Order, Ticket, make_engine

SEED_END = datetime(2026, 12, 1, 18, 0, tzinfo=UTC)
DAYS = 120
N_ACCOUNTS = 60
N_TICKETS = 2500
N_ORDERS = 900

# The three accounts the billing system also knows under a second id (project 4's duplicates).
DUPLICATE_ACCOUNTS = {"acc_0007": "cus_9107", "acc_0023": "cus_9123", "acc_0041": "cus_9141"}

REGIONS = {
    "us": ["America/New_York", "America/Chicago", "America/Los_Angeles"],
    "eu": ["Europe/London", "Europe/Berlin", "Europe/Madrid"],
    "apac": ["Asia/Kolkata", "Asia/Singapore", "Australia/Sydney"],
}

TOPICS: list[tuple[str, list[str], list[str]]] = [
    (
        "login",
        ["Can't log in after password reset", "Two-factor code never arrives", "Locked out of my account"],
        ["login", "auth"],
    ),
    (
        "sso",
        ["SSO with Okta fails with an invalid audience", "SAML login loops back to the sign-in page"],
        ["sso", "auth"],
    ),
    (
        "billing",
        ["Charged twice this month", "Invoice shows the wrong plan", "How do I change the card on file?"],
        ["billing"],
    ),
    (
        "refund",
        [
            "Refund for an order I cancelled",
            "Partial refund request for a damaged item",
            "Where is my refund?",
        ],
        ["refund", "orders"],
    ),
    (
        "integration",
        [
            "Slack integration stopped posting",
            "Webhook deliveries failing with 401",
            "API returns 429 all day",
        ],
        ["integration", "api"],
    ),
    (
        "bug",
        [
            "Ticket list does not load in Safari",
            "Attachments over 10 MB fail to upload",
            "Search misses new tickets",
        ],
        ["bug"],
    ),
    (
        "data",
        [
            "Export all tickets to CSV",
            "How long do you keep deleted tickets?",
            "Delete a customer's data (GDPR)",
        ],
        ["data", "privacy"],
    ),
    (
        "howto",
        ["How do I add an agent to my team?", "Set up business hours for SLAs", "Create a macro for refunds"],
        ["how-to"],
    ),
]

FOREIGN_SUBJECTS = {
    "es": ["No puedo iniciar sesión", "Me cobraron dos veces", "¿Dónde está mi reembolso?"],
    "de": ["Ich kann mich nicht anmelden", "Doppelte Abbuchung", "Wo bleibt meine Rückerstattung?"],
    "fr": ["Impossible de me connecter", "Facturé deux fois", "Où est mon remboursement ?"],
    "pt": ["Não consigo entrar", "Cobrança duplicada", "Onde está meu reembolso?"],
}


def _iso(dt: datetime) -> datetime:
    return dt.replace(microsecond=0)


def build(data_dir: Path, seed: int = 20261213) -> dict[str, int]:
    """Write helpdesk.db and billing.db into data_dir. Returns the row counts."""
    data_dir.mkdir(parents=True, exist_ok=True)
    for name in ("helpdesk.db", "billing.db"):
        (data_dir / name).unlink(missing_ok=True)

    fake = Faker("en_US")
    Faker.seed(seed)
    rng = random.Random(seed)
    start = SEED_END - timedelta(days=DAYS)

    engine = make_engine(f"sqlite:///{data_dir / 'helpdesk.db'}")
    Base.metadata.create_all(engine)

    accounts: list[Account] = []
    for i in range(1, N_ACCOUNTS + 1):
        region = rng.choice(list(REGIONS))
        accounts.append(
            Account(
                id=f"acc_{i:04d}",
                name=fake.unique.company(),
                plan=rng.choices(["starter", "team", "business"], weights=[5, 4, 2])[0],
                region=region,
                timezone=rng.choice(REGIONS[region]),
                created_at=_iso(start - timedelta(days=rng.randint(30, 900))),
            )
        )

    tickets: list[Ticket] = []
    for n in range(N_TICKETS):
        acc = rng.choices(accounts, weights=[3 if a.plan == "business" else 1 for a in accounts])[0]
        created = _iso(start + timedelta(seconds=rng.randint(0, DAYS * 86400)))
        # A cluster near midnight UTC makes the billing day differ from the helpdesk day (project 4).
        if n % 17 == 0:
            created = created.replace(hour=23, minute=rng.randint(30, 59))
        lang = rng.choices(["en", "es", "de", "fr", "pt"], weights=[86, 5, 4, 3, 2])[0]
        topic, subjects, tags = rng.choice(TOPICS)
        subject = rng.choice(FOREIGN_SUBJECTS[lang]) if lang != "en" else rng.choice(subjects)
        email = fake.email()
        body = (
            f"Hi team,\n\n{fake.paragraph(nb_sentences=3)}\n\n"
            f"You can reach me at {email}"
            + (f" or {fake.phone_number()}" if rng.random() < 0.3 else "")
            + ".\n\nThanks"
        )
        status = rng.choices(["open", "pending", "solved", "closed"], weights=[2, 1, 4, 5])[0]
        updated = min(SEED_END, created + timedelta(minutes=rng.randint(5, 60 * 24 * 10)))
        tickets.append(
            Ticket(
                id=10001 + n,
                account_id=acc.id,
                subject=subject,
                body=body,
                status=status,
                priority=rng.choices(["low", "normal", "high", "urgent"], weights=[3, 10, 4, 1])[0],
                channel=rng.choice(["email", "chat", "web", "phone"]),
                requester_email=email,
                language=lang,
                tags=[topic, *tags[1:]],
                created_at=created,
                updated_at=_iso(updated),
            )
        )

    orders: list[Order] = []
    products = [
        ("Starter seat", 1500),
        ("Team seat", 3900),
        ("Business seat", 9900),
        ("Onboarding pack", 25000),
    ]
    for n in range(N_ORDERS):
        acc = rng.choice(accounts)
        items: list[dict[str, int | str]] = []
        line_totals: list[int] = []
        for _ in range(rng.randint(1, 3)):
            name, price = rng.choice(products)
            quantity = rng.randint(1, 5)
            items.append({"name": name, "quantity": quantity, "unit_cents": price})
            line_totals.append(quantity * price)
        total = sum(line_totals)
        orders.append(
            Order(
                id=f"ord_{100001 + n}",
                account_id=acc.id,
                customer_email=fake.email(),
                items=items,
                total_cents=total,
                currency="USD",
                status=rng.choices(["paid", "shipped", "delivered", "refunded"], weights=[3, 3, 8, 1])[0],
                created_at=_iso(start + timedelta(seconds=rng.randint(0, DAYS * 86400))),
            )
        )

    with Session(engine, expire_on_commit=False) as s:
        s.add_all([*accounts, *tickets, *orders])
        s.commit()

    billed = _build_billing(data_dir, accounts, tickets)
    return {"accounts": len(accounts), "tickets": len(tickets), "orders": len(orders), "billing_rows": billed}


def _build_billing(data_dir: Path, accounts: list[Account], tickets: list[Ticket]) -> int:
    """The billing system: billable tickets per customer per LOCAL day, with three customers known twice."""
    meta = MetaData()
    customers = Table(
        "customers",
        meta,
        Column("id", String(16), primary_key=True),
        Column("name", String(120)),
        Column("helpdesk_account_id", String(16)),
        Column("timezone", String(64)),
    )
    usage = Table(
        "daily_ticket_usage",
        meta,
        Column("customer_id", String(16), primary_key=True),
        Column("day", Date, primary_key=True),
        Column("tickets", Integer),
    )
    engine = create_engine(f"sqlite:///{data_dir / 'billing.db'}")
    meta.create_all(engine)

    tz_of = {a.id: a.timezone for a in accounts}
    rows: dict[tuple[str, object], int] = {}
    for t in tickets:
        local_day = t.created_at.replace(tzinfo=UTC).astimezone(ZoneInfo(tz_of[t.account_id])).date()
        cust = t.account_id.replace("acc_", "cus_")
        # The duplicated customers: billing books every other ticket under the second id.
        if t.account_id in DUPLICATE_ACCOUNTS and t.id % 2 == 0:
            cust = DUPLICATE_ACCOUNTS[t.account_id]
        rows[(cust, local_day)] = rows.get((cust, local_day), 0) + 1

    with engine.begin() as conn:
        conn.execute(
            customers.insert(),
            [
                {
                    "id": a.id.replace("acc_", "cus_"),
                    "name": a.name,
                    "helpdesk_account_id": a.id,
                    "timezone": a.timezone,
                }
                for a in accounts
            ]
            + [
                {
                    "id": dup,
                    "name": next(a.name for a in accounts if a.id == acc) + " Inc",
                    "helpdesk_account_id": None,
                    "timezone": tz_of[acc],
                }
                for acc, dup in DUPLICATE_ACCOUNTS.items()
            ],
        )
        conn.execute(
            usage.insert(),
            [
                {"customer_id": c, "day": d, "tickets": n}
                for (c, d), n in sorted(rows.items(), key=lambda kv: str(kv[0]))
            ],
        )
    return len(rows)
