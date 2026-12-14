"""Build the six policy PDFs of the Helios help centre.

Run from the repo root:  uv run python helios/scripts/build_help_pdfs.py

The PDFs are committed under helios/src/helios/help_centre/files/. They are real text PDFs (not images),
built with reportlab, and deterministic: the same input gives the same bytes, so rebuilding does not
create noise in git. The pricing table uses merged header cells and wrapped cells on purpose: naive text
extraction flattens it into an ambiguous stream of numbers (one of the planted problems of Part 6).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from reportlab.lib import colors  # type: ignore[import-untyped]
from reportlab.lib.enums import TA_LEFT  # type: ignore[import-untyped]
from reportlab.lib.pagesizes import A4, landscape  # type: ignore[import-untyped]
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet  # type: ignore[import-untyped]
from reportlab.lib.units import mm  # type: ignore[import-untyped]
from reportlab.platypus import (  # type: ignore[import-untyped]
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

OUT_DIR = Path(__file__).resolve().parents[1] / "src" / "helios" / "help_centre" / "files"

INK = colors.HexColor("#1f2328")
MUTED = colors.HexColor("#57606a")
RULE = colors.HexColor("#d0d7de")
HEAD_BG = colors.HexColor("#eef1f4")
ACCENT = colors.HexColor("#1d5c8f")

_base = getSampleStyleSheet()
TITLE = ParagraphStyle(
    "t",
    parent=_base["Title"],
    fontName="Helvetica-Bold",
    fontSize=20,
    leading=24,
    alignment=TA_LEFT,
    textColor=INK,
    spaceAfter=4,
)
SUB = ParagraphStyle(
    "s",
    parent=_base["Normal"],
    fontName="Helvetica",
    fontSize=9.5,
    leading=13,
    textColor=MUTED,
    spaceAfter=10,
)
H2 = ParagraphStyle(
    "h2",
    parent=_base["Heading2"],
    fontName="Helvetica-Bold",
    fontSize=12.5,
    leading=16,
    textColor=INK,
    spaceBefore=10,
    spaceAfter=4,
)
BODY = ParagraphStyle(
    "b", parent=_base["Normal"], fontName="Helvetica", fontSize=10, leading=14, textColor=INK, spaceAfter=6
)
NOTE = ParagraphStyle(
    "n",
    parent=BODY,
    backColor=colors.HexColor("#f6f8fa"),
    borderColor=RULE,
    borderWidth=0.5,
    borderPadding=6,
    spaceBefore=4,
    spaceAfter=10,
)
CELL = ParagraphStyle("c", parent=BODY, fontSize=8.5, leading=11, spaceAfter=0)
CELL_HEAD = ParagraphStyle("ch", parent=CELL, fontName="Helvetica-Bold")


def p(text: str, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(text, style)


def bullets(items: list[str]) -> list[Flowable]:
    return [p(f"•&nbsp;&nbsp;{item}", ParagraphStyle("li", parent=BODY, leftIndent=10)) for item in items]


def table(
    rows: list[list[str]],
    widths: list[float],
    header_rows: int = 1,
    spans: list[tuple[tuple[int, int], tuple[int, int]]] | None = None,
) -> Table:
    data = [
        [p(cell, CELL_HEAD if r < header_rows or c == 0 else CELL) for c, cell in enumerate(row)]
        for r, row in enumerate(rows)
    ]
    t = Table(data, colWidths=widths, repeatRows=header_rows)
    style = [
        ("GRID", (0, 0), (-1, -1), 0.5, RULE),
        ("BACKGROUND", (0, 0), (-1, header_rows - 1), HEAD_BG),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for start, end in spans or []:
        style.append(("SPAN", start, end))
    t.setStyle(TableStyle(style))
    return t


def footer_for(label: str) -> Callable[[object, object], None]:
    def draw(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(doc.leftMargin, 12 * mm, f"Helios Support  |  {label}")
        canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 12 * mm, f"Page {doc.page}")
        canvas.setStrokeColor(ACCENT)
        canvas.setLineWidth(2)
        canvas.line(
            doc.leftMargin, doc.pagesize[1] - 14 * mm, doc.leftMargin + 24 * mm, doc.pagesize[1] - 14 * mm
        )
        canvas.restoreState()

    return draw


def build(
    name: str,
    title: str,
    story: list[Flowable],
    pagesize: tuple[float, float] = A4,
    footer: str | None = None,
) -> Path:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / name
    doc = SimpleDocTemplate(
        str(path),
        pagesize=pagesize,
        title=title,
        author="Helios Support",
        subject=title,
        creator="Helios help centre",
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        invariant=1,
    )
    draw = footer_for(footer or title)
    doc.build(story, onFirstPage=draw, onLaterPages=draw)
    return path


# --------------------------------------------------------------------------------------------- pricing
def pricing() -> Path:
    w = landscape(A4)[0] - 36 * mm
    plans = [
        ["Plan", "Price per agent per month", "", "Included", "", "", "Support", ""],
        [
            "",
            "Billed monthly",
            "Billed annually",
            "Agents",
            "Billable tickets per month",
            "API requests per minute, per client",
            "Hours",
            "Channels",
        ],
        [
            "Starter",
            "$19",
            "$15",
            "Up to 5",
            "1,000",
            "120",
            "Mon to Fri, 09:00 to 18:00 (region time zone)",
            "Email",
        ],
        ["Team", "$49", "$39", "Up to 50", "10,000", "120", "24 hours, Mon to Fri (24/5)", "Email, chat"],
        [
            "Business",
            "$99",
            "$79",
            "Unlimited",
            "50,000",
            "120 (up to 600 on request)",
            "24/7 for urgent issues, 24/5 for others",
            "Email, chat, phone",
        ],
    ]
    plan_table = table(
        plans,
        [w * f for f in (0.10, 0.10, 0.10, 0.09, 0.12, 0.15, 0.20, 0.14)],
        header_rows=2,
        spans=[((0, 0), (0, 1)), ((1, 0), (2, 0)), ((3, 0), (5, 0)), ((6, 0), (7, 0))],
    )
    features = [
        ["Feature", "Starter", "Team", "Business"],
        ["Channels: email and web form", "Yes", "Yes", "Yes"],
        ["Channel: chat widget", "No", "Yes", "Yes"],
        ["Channel: phone", "No", "No", "Yes"],
        ["Light agents (no paid seat)", "No", "Up to 25", "Unlimited"],
        ["Single sign-on (SAML 2.0, OpenID Connect)", "No", "Yes", "Yes"],
        ["SCIM user provisioning", "No", "No", "Yes"],
        ["Two-step verification", "Yes", "Yes", "Yes"],
        ["Audit log history", "30 days", "90 days", "1 year"],
        ["Monthly uptime commitment", "None", "99.9%", "99.95%"],
        ["First response, urgent priority", "8 business hours", "2 hours", "1 hour, 24/7"],
        ["Overage per billable ticket", "$0.04", "$0.04", "$0.03"],
        ["Data region choice (us, eu, apac)", "Yes", "Yes", "Yes"],
        ["Region migration", "No", "No", "Yes"],
        ["Pay by bank transfer (annual billing)", "No", "No", "Yes"],
    ]
    feature_table = table(features, [w * 0.40, w * 0.20, w * 0.20, w * 0.20])
    story: list[Flowable] = [
        p("Pricing and plans", TITLE),
        p(
            "Prices and plan contents effective 1 May 2026. All prices in US dollars, per agent per month, "
            "excluding tax.",
            SUB,
        ),
        p("Plans and prices", H2),
        plan_table,
        Spacer(1, 6),
        p(
            "Annual billing is paid up front for twelve months. Every new workspace starts with a 14-day "
            "free "
            "trial of the Team plan. Billable tickets above the included amount are charged as overage on "
            "the "
            "next invoice; days are counted in the account's time zone."
        ),
        KeepTogether([p("Features by plan", H2), feature_table]),
        Spacer(1, 6),
        p(
            "Changes on 1 May 2026: single sign-on was added to the Team plan, included billable tickets "
            "were "
            "raised on every plan, and Team audit log history went from 30 to 90 days. Prices did not "
            "change.",
            NOTE,
        ),
    ]
    return build("pricing-and-plans.pdf", "Pricing and plans", story, pagesize=landscape(A4))


# ---------------------------------------------------------------------------------------------- refunds
def refund_v3() -> Path:
    story: list[Flowable] = [
        p("Refund policy", TITLE),
        p("Version 3. Effective for charges made on or after 1 March 2026. Replaces version 2.", SUB),
        p("1. Refund window", H2),
        p(
            "The customer may request a full refund within <b>30 days</b> of (a) the first payment for a new "
            "subscription, on monthly or annual billing, or (b) the renewal charge of an annual "
            "subscription. "
            "The 30 days are calendar days counted from the invoice date."
        ),
        p("2. Charges that are not refundable", H2),
        *bullets(
            [
                "Monthly renewal charges (the second and later monthly payments).",
                "Overage charges for billable tickets above the plan allowance.",
                "Prorated charges for added agents. Removing agents gives account credit, not a refund.",
                "Any charge older than 30 days, including the unused part of an annual term.",
            ]
        ),
        p("3. How to request a refund", H2),
        p(
            "The workspace owner requests the refund from Settings, Billing, Request a refund, or by email "
            "to "
            "billing@helios.example from the owner's address, quoting the invoice number. Approved refunds "
            "are "
            "returned to the original payment method within 5 to 10 business days."
        ),
        p("4. Effect on the subscription", H2),
        p(
            "A refund of the first payment of a new subscription cancels that subscription. A refund of an "
            "annual renewal ends the subscription at the date of the refund. The workspace then follows the "
            "normal cancellation timeline: 30 days read-only, then deletion."
        ),
        p("5. Service credits", H2),
        p(
            "Service credits for missed uptime commitments are applied to future invoices. They are not "
            "refunds and are never paid out in cash."
        ),
        p(
            "What changed from version 2: the refund window went from 14 to 30 days and now also covers the "
            "first payment of a monthly subscription.",
            NOTE,
        ),
    ]
    return build("refund-policy-v3.pdf", "Refund policy", story, footer="Refund policy, version 3")


def refund_v2() -> Path:
    story: list[Flowable] = [
        p("Refund policy (version 2)", TITLE),
        p("Version 2. Effective for charges made from 1 June 2024 to 28 February 2026.", SUB),
        p(
            "Superseded. This version was replaced by version 3 on 1 March 2026 and no longer applies to new "
            "charges. It is kept for reference only.",
            NOTE,
        ),
        p("1. Refund window", H2),
        p(
            "The customer may request a full refund of an <b>annual</b> subscription within <b>14 days</b> "
            "of "
            "the purchase or renewal date. After 14 days the annual charge is not refundable; the workspace "
            "remains active until the end of the term."
        ),
        p("2. Monthly subscriptions", H2),
        p(
            "Monthly subscription charges are not refundable, including the first payment. On cancellation "
            "the workspace remains active until the end of the paid month."
        ),
        p("3. How to request a refund", H2),
        p(
            "The owner cancels the subscription in Settings, Billing and emails billing@helios.example "
            "within "
            "the 14 days, quoting the invoice number. Refunds are returned to the card used for payment "
            "within "
            "10 business days."
        ),
        p("4. Overage", H2),
        p("Overage charges are not refundable."),
    ]
    return build(
        "refund-policy-v2.pdf",
        "Refund policy (version 2)",
        story,
        footer="Refund policy, version 2 (superseded)",
    )


# ------------------------------------------------------------------------------------------------- SLA
def sla() -> Path:
    w = A4[0] - 36 * mm
    hours = [
        ["Plan", "Channels", "Support hours"],
        [
            "Starter",
            "Email",
            "Monday to Friday, 09:00 to 18:00 in the region support time zone "
            "(us: America/New_York, eu: Europe/Dublin, apac: Asia/Singapore). Closed on public holidays.",
        ],
        ["Team", "Email, chat", "24 hours a day, Monday to Friday (24/5)"],
        ["Business", "Email, chat, phone", "24/7 for urgent issues; 24/5 for everything else"],
    ]
    targets = [
        ["Priority", "First response target", "", ""],
        ["", "Starter", "Team", "Business"],
        ["Urgent", "8 business hours", "2 hours", "1 hour, 24/7"],
        ["High", "12 business hours", "4 hours", "2 hours"],
        ["Normal", "24 business hours", "8 hours", "4 hours"],
        ["Low", "48 business hours", "24 hours", "12 hours"],
    ]
    credits = [
        ["Monthly uptime", "Service credit", ""],
        ["", "Team (commitment 99.9%)", "Business (commitment 99.95%)"],
        ["Below the commitment, at least 99.5%", "10%", "10%"],
        ["Below 99.5%, at least 99.0%", "10%", "25%"],
        ["Below 99.0%", "25%", "50%"],
    ]
    story: list[Flowable] = [
        p("Service levels by plan", TITLE),
        p("Support hours, first response targets and uptime commitments. Effective 1 May 2026.", SUB),
        p("1. Support hours and channels", H2),
        table(hours, [w * 0.16, w * 0.20, w * 0.64]),
        p("2. First response targets", H2),
        p(
            "Time from when the customer opens a request with Helios support to the first reply from a "
            "person. Automatic acknowledgements do not count. Targets are not guarantees and do not give "
            "service credits."
        ),
        table(targets, [w * 0.25] * 4, header_rows=2, spans=[((0, 0), (0, 1)), ((1, 0), (3, 0))]),
        p("3. Uptime commitment", H2),
        p(
            "Availability is measured per calendar month as the share of minutes in which the agent console "
            "and the API answered correctly. Planned maintenance announced at least 48 hours in advance is "
            "excluded. Starter has no contractual uptime commitment."
        ),
        table(
            credits, [w * 0.40, w * 0.30, w * 0.30], header_rows=2, spans=[((0, 0), (0, 1)), ((1, 0), (2, 0))]
        ),
        Spacer(1, 6),
        p(
            "Credits are a percentage of the monthly subscription fee for the affected month. The owner "
            "claims "
            "them by email to billing@helios.example within 30 days after the end of that month. Credits are "
            "applied to the next invoice and are not refunds."
        ),
    ]
    return build("sla-by-plan.pdf", "Service levels by plan", story)


# ------------------------------------------------------------------------------------------------- DPA
def dpa() -> Path:
    w = A4[0] - 36 * mm
    terms = [
        ["Topic", "What the addendum says"],
        [
            "Roles",
            "The customer is the controller; Helios is the processor of personal data in tickets, "
            "requesters and attachments.",
        ],
        [
            "Purpose",
            "Helios processes personal data only to provide the service and on the customer's "
            "documented instructions.",
        ],
        [
            "Location",
            "Data is stored in the data region chosen when the workspace was created (us, eu or "
            "apac). Exceptions: email delivery, payment processing and support access, as described in the "
            "Data residency article.",
        ],
        [
            "Subprocessors",
            "Listed in Settings, Legal, Subprocessors. Helios gives at least 30 days' notice "
            "before adding a subprocessor; the customer may object within that period.",
        ],
        [
            "Security",
            "Encryption in transit (TLS 1.2 or later) and at rest (AES-256), access control and "
            "logging, as described in the Security overview.",
        ],
        [
            "Personal data breach",
            "Helios notifies the customer without undue delay and no later than "
            "48 hours after becoming aware of a breach affecting the customer's data.",
        ],
        [
            "Assistance",
            "Helios provides tools for access, export, redaction and deletion so the customer "
            "can answer data subject requests.",
        ],
        [
            "Deletion",
            "Production data is deleted no later than 60 days after the subscription ends "
            "(30 days read-only, then deletion within 30 days). Backups expire 35 days after that.",
        ],
        [
            "Audits",
            "Helios makes its latest independent audit report available on request, under a "
            "confidentiality agreement, once a year.",
        ],
    ]
    story: list[Flowable] = [
        p("Data processing addendum summary", TITLE),
        p(
            "A plain-language summary of the Helios data processing addendum (DPA), version 2026-06. The "
            "signed addendum prevails over this summary.",
            SUB,
        ),
        p(
            "The DPA is available on every plan. The workspace owner signs it in Settings, Legal, Data "
            "processing addendum, and receives a signed copy by email."
        ),
        p("Key terms", H2),
        table(terms, [w * 0.22, w * 0.78]),
    ]
    return build("data-processing-addendum-summary.pdf", "Data processing addendum summary", story)


# -------------------------------------------------------------------------------------------- security
def security() -> Path:
    story: list[Flowable] = [
        p("Security overview", TITLE),
        p("How Helios protects customer data. Last reviewed September 2026.", SUB),
        p("Encryption", H2),
        *bullets(
            [
                "All connections use TLS 1.2 or later. Older protocols are refused.",
                "Data at rest, including attachments and backups, is encrypted with AES-256.",
                "API client secrets and webhook secrets are stored hashed or encrypted and shown only once.",
            ]
        ),
        p("Access to customer data", H2),
        *bullets(
            [
                "Helios staff access a workspace only to provide support or keep the service running.",
                "Every staff access is recorded in the customer's audit log.",
                "Staff accounts use single sign-on and hardware security keys.",
            ]
        ),
        p("Account security for customers", H2),
        *bullets(
            [
                "Two-step verification with authenticator apps on every plan; administrators can require it.",
                "Single sign-on with SAML 2.0 or OpenID Connect on Team and Business.",
                "SCIM provisioning on Business.",
                "Audit log history: 30 days on Starter, 90 days on Team, 1 year on Business.",
            ]
        ),
        p("Infrastructure and backups", H2),
        p(
            "Each data region runs in separate cloud infrastructure. Encrypted backups are taken daily and "
            "kept "
            "for 35 days. Recovery is tested every quarter."
        ),
        p("Testing and audits", H2),
        p(
            "An independent firm runs a penetration test of the application every year. An independent "
            "auditor reviews our security controls annually; the report is available to customers on request "
            "under a confidentiality agreement."
        ),
        p("Incidents", H2),
        p(
            "Security incidents are handled by an on-call team around the clock. Affected customers are "
            "notified within 48 hours of Helios becoming aware of a personal data breach, as set out in the "
            "data processing addendum."
        ),
        p("Reporting a vulnerability", H2),
        p(
            "Email security@helios.example with the details. We reply within two business days and do not "
            "take "
            "action against good-faith research that respects customer data."
        ),
    ]
    return build("security-overview.pdf", "Security overview", story)


BUILDERS = (pricing, refund_v3, refund_v2, sla, dpa, security)


def main() -> None:
    for builder in BUILDERS:
        path = builder()
        print(f"wrote {path.relative_to(Path.cwd()) if path.is_relative_to(Path.cwd()) else path}")


if __name__ == "__main__":
    main()
