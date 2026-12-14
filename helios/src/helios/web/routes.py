"""The support agents' web console: server-rendered pages under /console."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session

from helios.db import Account, Order, Ticket

HERE = Path(__file__).parent
STATUSES = ["open", "pending", "solved", "closed"]
UNRESOLVED = ["open", "pending"]
PRIORITIES = ["urgent", "high", "normal", "low"]
LANGUAGES = {"en": "English", "es": "Spanish", "de": "German", "fr": "French", "pt": "Portuguese"}
PAGE_SIZE = 50

templates = Jinja2Templates(directory=HERE / "templates")
router = APIRouter(prefix="/console", include_in_schema=False)


# ---------------------------------------------------------------- formatting


def _fmt_dt(value: datetime | None) -> str:
    return f"{value.day} {value:%b %Y, %H:%M}" if value else ""


def _fmt_date(value: datetime | None) -> str:
    return f"{value.day} {value:%b %Y}" if value else ""


def _fmt_money(cents: int, currency: str = "USD") -> str:
    symbol = "$" if currency == "USD" else f"{currency} "
    return f"{symbol}{cents / 100:,.2f}"


def _fmt_int(value: int) -> str:
    return f"{value:,}"


def _iso(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%SZ")


templates.env.filters["dt"] = _fmt_dt
templates.env.filters["date"] = _fmt_date
templates.env.filters["money"] = _fmt_money
templates.env.filters["num"] = _fmt_int
templates.env.filters["iso"] = _iso
templates.env.globals["LANGUAGES"] = LANGUAGES
templates.env.globals["STATUSES"] = STATUSES
templates.env.globals["PRIORITIES"] = PRIORITIES


# ---------------------------------------------------------------- helpers


def _session(request: Request) -> Iterator[Session]:
    with request.app.state.sessions() as session:
        yield session


SessionDep = Annotated[Session, Depends(_session)]


def _render(request: Request, name: str, status_code: int = 200, **context: Any) -> HTMLResponse:
    return templates.TemplateResponse(request, name, context, status_code=status_code)


def _not_found(request: Request, what: str) -> HTMLResponse:
    return _render(request, "not_found.html", status_code=404, what=what, nav="")


def _status_counts(session: Session, base_filters: list[Any]) -> dict[str, int]:
    rows = session.execute(
        select(Ticket.status, func.count()).where(*base_filters).group_by(Ticket.status)
    ).all()
    counts = {s: 0 for s in STATUSES}
    counts.update({status: n for status, n in rows})
    return counts


def _as_of(session: Session) -> datetime:
    """The reference time for ages: the latest activity in the helpdesk (stable for the seeded data)."""
    latest = session.scalar(select(func.max(Ticket.updated_at)))
    return latest or datetime.now(UTC).replace(tzinfo=None)


# ---------------------------------------------------------------- inbox


@router.get("", response_class=HTMLResponse)
def inbox(
    request: Request,
    session: SessionDep,
    status: str = "",
    priority: str = "",
    account: str = "",
    q: str = "",
    page: int = 1,
) -> HTMLResponse:
    status = status if status in STATUSES else ""
    priority = priority if priority in PRIORITIES else ""
    q = q.strip()

    base: list[Any] = []
    if priority:
        base.append(Ticket.priority == priority)
    if account:
        base.append(Ticket.account_id == account)
    if q:
        like = f"%{q}%"
        clauses: list[ColumnElement[bool]] = [
            Ticket.subject.ilike(like),
            Ticket.body.ilike(like),
            Ticket.requester_email.ilike(like),
        ]
        if q.lstrip("#").isdigit():
            clauses.append(Ticket.id == int(q.lstrip("#")))
        base.append(or_(*clauses))

    counts = _status_counts(session, base)
    filters = [*base, Ticket.status == status] if status else base
    total = counts[status] if status else sum(counts.values())
    pages = max(1, ceil(total / PAGE_SIZE))
    page = min(max(page, 1), pages)

    rows = session.execute(
        select(Ticket, Account.name)
        .join(Account, Account.id == Ticket.account_id)
        .where(*filters)
        .order_by(Ticket.updated_at.desc(), Ticket.id.desc())
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()
    accounts = session.execute(select(Account.id, Account.name).order_by(Account.name)).all()

    params = {"status": status, "priority": priority, "account": account, "q": q}

    def link(**changes: Any) -> str:
        merged = {**params, **changes}
        query = urlencode(
            {k: v for k, v in merged.items() if v not in ("", None) and not (k == "page" and v == 1)}
        )
        return f"/console?{query}" if query else "/console"

    first = (page - 1) * PAGE_SIZE + 1 if total else 0
    return _render(
        request,
        "inbox.html",
        nav="inbox",
        rows=rows,
        counts=counts,
        all_count=sum(counts.values()),
        total=total,
        first=first,
        last=min(page * PAGE_SIZE, total),
        page=page,
        pages=pages,
        params=params,
        accounts=accounts,
        link=link,
        filtered=bool(priority or account or q),
    )


# ---------------------------------------------------------------- ticket


@router.get("/tickets/{ticket_id}", response_class=HTMLResponse)
def ticket_view(request: Request, session: SessionDep, ticket_id: str, updated: int = 0) -> HTMLResponse:
    ticket = session.get(Ticket, int(ticket_id)) if ticket_id.isdigit() else None
    if ticket is None:
        return _not_found(request, f"Ticket #{ticket_id}")
    account = session.get(Account, ticket.account_id)
    orders = session.scalars(
        select(Order).where(Order.account_id == ticket.account_id).order_by(Order.created_at.desc()).limit(8)
    ).all()
    other_open = session.scalar(
        select(func.count())
        .select_from(Ticket)
        .where(Ticket.account_id == ticket.account_id, Ticket.status.in_(UNRESOLVED), Ticket.id != ticket.id)
    )
    return _render(
        request,
        "ticket.html",
        nav="inbox",
        ticket=ticket,
        account=account,
        orders=orders,
        other_open=other_open or 0,
        updated=bool(updated),
    )


@router.post("/tickets/{ticket_id}", response_model=None)
def ticket_update(
    request: Request,
    session: SessionDep,
    ticket_id: str,
    status: Annotated[str, Form()],
    priority: Annotated[str, Form()],
) -> Response:
    ticket = session.get(Ticket, int(ticket_id)) if ticket_id.isdigit() else None
    if ticket is None:
        return _not_found(request, f"Ticket #{ticket_id}")
    if status not in STATUSES or priority not in PRIORITIES:
        return _render(request, "not_found.html", status_code=422, what="That status or priority", nav="")
    if (ticket.status, ticket.priority) != (status, priority):
        ticket.status = status
        ticket.priority = priority
        ticket.updated_at = datetime.now(UTC).replace(tzinfo=None, microsecond=0)
        session.commit()
    return RedirectResponse(f"/console/tickets/{ticket_id}?updated=1", status_code=303)


# ---------------------------------------------------------------- account


@router.get("/accounts/{account_id}", response_class=HTMLResponse)
def account_view(request: Request, session: SessionDep, account_id: str) -> HTMLResponse:
    account = session.get(Account, account_id)
    if account is None:
        return _not_found(request, f"Account {account_id}")
    open_tickets = session.scalars(
        select(Ticket)
        .where(Ticket.account_id == account_id, Ticket.status.in_(UNRESOLVED))
        .order_by(Ticket.updated_at.desc())
    ).all()
    counts = _status_counts(session, [Ticket.account_id == account_id])
    orders = session.scalars(
        select(Order).where(Order.account_id == account_id).order_by(Order.created_at.desc()).limit(10)
    ).all()
    order_total = session.scalar(
        select(func.coalesce(func.sum(Order.total_cents), 0)).where(Order.account_id == account_id)
    )
    order_count = session.scalar(
        select(func.count()).select_from(Order).where(Order.account_id == account_id)
    )
    return _render(
        request,
        "account.html",
        nav="",
        account=account,
        open_tickets=open_tickets,
        counts=counts,
        orders=orders,
        order_total=order_total or 0,
        order_count=order_count or 0,
    )


# ---------------------------------------------------------------- reports


@router.get("/reports", response_class=HTMLResponse)
def reports(request: Request, session: SessionDep) -> HTMLResponse:
    as_of = _as_of(session)
    by_status = _status_counts(session, [])
    prio_rows = session.execute(
        select(Ticket.priority, func.count()).where(Ticket.status.in_(UNRESOLVED)).group_by(Ticket.priority)
    ).all()
    by_priority = {p: 0 for p in PRIORITIES}
    by_priority.update({p: n for p, n in prio_rows})

    oldest = session.execute(
        select(Ticket, Account.name)
        .join(Account, Account.id == Ticket.account_id)
        .where(Ticket.status == "open")
        .order_by(Ticket.created_at.asc())
        .limit(10)
    ).all()

    # Tickets created per week, the last 12 full or partial weeks ending at as_of.
    week_end = as_of
    weeks: list[dict[str, Any]] = []
    counts: list[int] = []
    for i in range(11, -1, -1):
        end = week_end - timedelta(days=7 * i)
        start = end - timedelta(days=7)
        n = session.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.created_at > start, Ticket.created_at <= end)
        )
        counts.append(n or 0)
        weeks.append({"start": start + timedelta(seconds=1), "end": end, "count": n or 0})
    peak = max(counts, default=0)
    scale_max = max(10, ceil(peak / 50) * 50) if peak > 50 else max(10, ceil(peak / 10) * 10)
    ticks = [round(scale_max * f) for f in (0, 0.25, 0.5, 0.75, 1)]

    oldest_age = (as_of - oldest[0][0].created_at).days if oldest else 0
    return _render(
        request,
        "reports.html",
        nav="reports",
        as_of=as_of,
        by_status=by_status,
        status_max=max(by_status.values()) or 1,
        by_priority=by_priority,
        priority_max=max(by_priority.values()) or 1,
        unresolved=by_status["open"] + by_status["pending"],
        oldest=oldest,
        oldest_age=oldest_age,
        weeks=weeks,
        scale_max=scale_max,
        ticks=ticks,
    )


def register(app: FastAPI) -> None:
    app.mount("/console/static", StaticFiles(directory=HERE / "static"), name="console-static")
    app.include_router(router)
