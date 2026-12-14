"""The help centre corpus: HTML articles on disk, their metadata, the policy PDFs and keyword search."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import date
from functools import cache
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARTICLES_DIR = HERE / "articles"
FILES_DIR = HERE / "files"

CATEGORIES: tuple[tuple[str, str], ...] = (
    ("Getting started", "Set up your workspace, connect your channels and invite your team."),
    ("Account and SSO", "Roles, passwords, two-step verification and single sign-on."),
    ("Billing and plans", "Plans, prices, invoices, taxes and how usage is counted."),
    ("Refunds and cancellations", "Refunds, cancelling and what happens to your workspace."),
    ("SLAs and support hours", "When and how to reach us, and what we commit to."),
    ("Data retention and privacy", "Retention, deletion, export, data regions and the DPA."),
    ("Integrations and API", "The REST API, rate limits, webhooks and signatures."),
    ("Troubleshooting", "Fixes for the problems customers ask us about most."),
)

# name (without .pdf) -> (title, one-line description)
PDF_FILES: dict[str, tuple[str, str]] = {
    "pricing-and-plans": ("Pricing and plans", "Prices, included usage and features for every plan."),
    "refund-policy-v3": ("Refund policy", "Version 3, effective 1 March 2026."),
    "refund-policy-v2": ("Refund policy (version 2)", "Previous version, kept for reference."),
    "sla-by-plan": ("Service levels by plan", "Support hours, response targets and uptime credits."),
    "data-processing-addendum-summary": (
        "Data processing addendum summary",
        "A plain-language summary of the DPA.",
    ),
    "security-overview": ("Security overview", "Encryption, access, testing and incident handling."),
}

_ARTICLE_RE = re.compile(r"<article>(.*)</article>", re.S)
_TAG_RE = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[a-z0-9]+(?:[-_.][a-z0-9]+)*")


@dataclass(frozen=True)
class Article:
    slug: str
    title: str
    category: str
    updated_at: date
    version: int
    description: str
    body_html: str
    text: str

    @property
    def updated_label(self) -> str:
        return f"{self.updated_at.day} {self.updated_at:%B %Y}"


class _HeadParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.meta: dict[str, str] = {}
        self.title = ""
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "title":
            self._in_title = True
        elif tag == "meta":
            values = dict(attrs)
            if values.get("name") and values.get("content") is not None:
                self.meta[str(values["name"])] = str(values["content"])

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title += data


def html_to_text(fragment: str) -> str:
    text = re.sub(r"\s+", " ", html.unescape(_TAG_RE.sub(" ", fragment))).strip()
    return re.sub(r" ([.,;:!?)])", r"\1", text)


def parse_article(path: Path) -> Article:
    raw = path.read_text(encoding="utf-8")
    head = _HeadParser()
    head.feed(raw.split("<body>", 1)[0])
    match = _ARTICLE_RE.search(raw)
    if not match:
        raise ValueError(f"{path.name}: no <article> element")
    body = match.group(1).strip()
    return Article(
        slug=path.stem,
        title=html.unescape(head.title.strip()),
        category=head.meta["helios:category"],
        updated_at=date.fromisoformat(head.meta["helios:updated"]),
        version=int(head.meta["helios:version"]),
        description=head.meta.get("description", ""),
        body_html=body,
        text=html_to_text(body),
    )


@cache
def load_articles() -> dict[str, Article]:
    articles = {path.stem: parse_article(path) for path in sorted(ARTICLES_DIR.glob("*.html"))}
    known = {name for name, _ in CATEGORIES}
    for article in articles.values():
        if article.category not in known:
            raise ValueError(f"{article.slug}: unknown category {article.category!r}")
    return articles


def by_category() -> list[tuple[str, str, list[Article]]]:
    articles = load_articles().values()
    return [
        (name, blurb, sorted((a for a in articles if a.category == name), key=lambda a: a.title))
        for name, blurb in CATEGORIES
    ]


def pdf_path(name: str) -> Path | None:
    """The PDF for a name from PDF_FILES, or None. Only known names resolve, so no path tricks."""
    if name not in PDF_FILES:
        return None
    path = FILES_DIR / f"{name}.pdf"
    return path if path.is_file() else None


@dataclass(frozen=True)
class SearchHit:
    article: Article
    score: float
    snippet: str


def _terms(text: str) -> list[str]:
    return _WORD_RE.findall(text.lower())


def _snippet(text: str, terms: list[str], width: int = 220) -> str:
    lowered = text.lower()
    positions = [lowered.find(t) for t in terms if lowered.find(t) >= 0]
    start = max(0, min(positions) - 60) if positions else 0
    piece = text[start : start + width].strip()
    return ("…" if start else "") + piece + ("…" if start + width < len(text) else "")


def search(query: str, limit: int = 20) -> list[SearchHit]:
    """Keyword search: every query word must appear; title matches weigh more than body matches."""
    terms = [t for t in _terms(query) if len(t) > 1 or t.isdigit()]
    if not terms:
        return []
    hits: list[SearchHit] = []
    for article in load_articles().values():
        title_words = _terms(article.title + " " + article.description)
        body_words = _terms(article.text)
        score = 0.0
        for term in terms:
            in_title = sum(1 for w in title_words if w.startswith(term))
            in_body = sum(1 for w in body_words if w.startswith(term))
            if not in_title and not in_body:
                break
            score += 10 * in_title + min(in_body, 10)
        else:
            hits.append(SearchHit(article, score, _snippet(article.text, terms)))
    hits.sort(key=lambda h: (-h.score, h.article.title))
    return hits[:limit]
