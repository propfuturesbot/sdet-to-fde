"""The public help centre: pages render, PDFs are real text PDFs, and the planted problems stay planted."""

from __future__ import annotations

import io
import json
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helios.help_centre import routes
from helios.help_centre.corpus import CATEGORIES, HERE, PDF_FILES, load_articles, search
from markupsafe import escape
from pypdf import PdfReader

ARTICLES = load_articles()
EVAL = json.loads((HERE / "eval_questions.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def client() -> TestClient:
    app = FastAPI()
    routes.register(app)
    return TestClient(app)


def test_corpus_size_and_categories() -> None:
    assert 38 <= len(ARTICLES) <= 50
    used = {a.category for a in ARTICLES.values()}
    assert used == {name for name, _ in CATEGORIES}


@pytest.mark.parametrize("slug", sorted(ARTICLES))
def test_every_article_renders(client: TestClient, slug: str) -> None:
    response = client.get(f"/help/{slug}")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    article = ARTICLES[slug]
    assert f"<h1>{escape(article.title)}</h1>" in response.text
    assert article.category in response.text


def test_unknown_article_is_404(client: TestClient) -> None:
    assert client.get("/help/no-such-article").status_code == 404


def test_index_lists_every_category_and_article(client: TestClient) -> None:
    response = client.get("/help")
    assert response.status_code == 200
    for name, _ in CATEGORIES:
        assert f"<h2>{name}</h2>" in response.text
    for slug in ARTICLES:
        assert f'href="/help/{slug}"' in response.text
    for name in PDF_FILES:
        assert f'href="/help/files/{name}.pdf"' in response.text


@pytest.mark.parametrize("name", sorted(PDF_FILES))
def test_every_pdf_is_served_with_extractable_text(client: TestClient, name: str) -> None:
    response = client.get(f"/help/files/{name}.pdf")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    reader = PdfReader(io.BytesIO(response.content))
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    title = PDF_FILES[name][0]
    assert title in text
    assert len(text) > 400


def test_unknown_or_tricky_pdf_names_are_404(client: TestClient) -> None:
    assert client.get("/help/files/nope.pdf").status_code == 404
    assert client.get("/help/files/..%2F..%2Fsettings.pdf").status_code == 404


def test_search_finds_articles(client: TestClient) -> None:
    hits = search("webhook signature")
    assert hits[0].article.slug == "verify-webhook-signatures"
    response = client.get("/help/search", params={"q": "rate limit"})
    assert response.status_code == 200
    assert 'href="/help/api-rate-limits"' in response.text
    empty = client.get("/help/search", params={"q": "zzzxqv"})
    assert empty.status_code == 200
    assert "No results" in empty.text
    assert client.get("/help/search").status_code == 200


def test_eval_questions_reference_existing_sources() -> None:
    assert 35 <= len(EVAL) <= 50
    ids = [q["id"] for q in EVAL]
    assert len(ids) == len(set(ids))
    pdfs = {f"{name}.pdf" for name in PDF_FILES}
    for q in EVAL:
        assert set(q) == {"id", "question", "answer", "source_slugs", "type"}
        assert q["type"] in {"answerable", "unanswerable", "conflict", "table"}
        for source in q["source_slugs"]:
            assert source in ARTICLES or source in pdfs, f"{q['id']}: unknown source {source}"
        if q["type"] == "unanswerable":
            assert q["source_slugs"] == []
        else:
            assert q["source_slugs"]
    unanswerable = [q for q in EVAL if q["type"] == "unanswerable"]
    assert len(unanswerable) >= 6


def _refund_days(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"within (\d+) days", text)}


def test_the_two_refund_articles_really_disagree() -> None:
    current, old = ARTICLES["refund-policy"], ARTICLES["cancel-and-get-refund"]
    assert 30 in _refund_days(current.text) and 14 not in _refund_days(current.text)
    assert 14 in _refund_days(old.text) and 30 not in _refund_days(old.text)
    assert current.updated_at > old.updated_at
    assert current.version > old.version


def test_stale_sso_article_predates_the_plan_change() -> None:
    stale, change = ARTICLES["sso-requirements"], ARTICLES["whats-new-2026-plans"]
    assert stale.updated_at < change.updated_at
    assert "Business plan</strong> feature" in stale.body_html
    assert "Team" in change.text and "single sign-on" in change.text


def test_superseded_refund_pdf_says_so() -> None:
    text = "\n".join(p.extract_text() for p in PdfReader(HERE / "files" / "refund-policy-v2.pdf").pages)
    assert "14 days" in text and "Superseded" in text
    current = "\n".join(p.extract_text() for p in PdfReader(HERE / "files" / "refund-policy-v3.pdf").pages)
    assert "30 days" in current
