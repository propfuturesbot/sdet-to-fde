"""The public help centre: /help, /help/{slug}, /help/search and /help/files/{name}.pdf."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.templating import Jinja2Templates

from helios.help_centre.corpus import PDF_FILES, by_category, load_articles, pdf_path, search

templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))
router = APIRouter(prefix="/help", tags=["help centre"])


def _documents() -> list[dict[str, str]]:
    return [{"name": name, "title": title, "blurb": blurb} for name, (title, blurb) in PDF_FILES.items()]


@router.get("", response_class=HTMLResponse)
def help_index(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request, "index.html", {"categories": by_category(), "documents": _documents(), "query": ""}
    )


@router.get("/search", response_class=HTMLResponse)
def help_search(request: Request, q: str = "") -> HTMLResponse:
    query = q.strip()[:200]
    return templates.TemplateResponse(
        request, "search.html", {"query": query, "hits": search(query) if query else []}
    )


@router.get("/files/{name}.pdf")
def help_file(name: str) -> FileResponse:
    path = pdf_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="No such document")
    return FileResponse(
        path, media_type="application/pdf", filename=path.name, content_disposition_type="inline"
    )


@router.get("/{slug}", response_class=HTMLResponse)
def help_article(request: Request, slug: str) -> HTMLResponse:
    articles = load_articles()
    article = articles.get(slug)
    if article is None:
        return templates.TemplateResponse(
            request, "not_found.html", {"query": "", "slug": slug}, status_code=404
        )
    related = sorted(
        (a for a in articles.values() if a.category == article.category and a.slug != slug),
        key=lambda a: a.title,
    )
    return templates.TemplateResponse(
        request, "article.html", {"article": article, "related": related, "query": ""}
    )


def register(app: FastAPI) -> None:
    app.include_router(router)
