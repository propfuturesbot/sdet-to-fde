"""Parse the help centre into clean text: HTML articles and policy PDFs, headings and tables kept.

Every document comes out as the same small Markdown dialect: `## Heading` lines, paragraphs, `- ` list items
and tables as `| a | b |` rows under one combined header row. Chunking, retrieval and the prompt only ever see
this text, so a parser mistake here (a flattened table, a lost heading) silently breaks every step after it.
That is why `parse_report` exists: look at what the parser produced before trusting any answer built on it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from bs4 import BeautifulSoup, Tag
from pypdf import PdfReader

PUBLIC, INTERNAL = "public", "internal"

_BLOCKS = ["h2", "h3", "h4", "p", "li", "table", "pre", "dt", "dd"]
_SPACES = re.compile(r"\s+")
_PDF_FOOTER = re.compile(r"^Helios Support\s+\|.*Page \d+$")
_DAY_MONTH_YEAR = re.compile(
    r"\b(\d{1,2} )?(January|February|March|April|May|June|July|August|September|October|November|December)"
    r" (\d{4})\b"
)
_YEAR_MONTH = re.compile(r"\bversion (\d{4})-(\d{2})\b")
_VERSION_IN_NAME = re.compile(r"-v(\d+)$")
_SPACE_BEFORE_PUNCT = re.compile(r" ([.,;:!?)])")


@dataclass(frozen=True)
class Document:
    """One parsed help centre document. `slug` is the article slug, or the PDF file name ending in `.pdf`
    (the same ids the eval set uses). `url` is None for internal documents, which are not on the website."""

    slug: str
    title: str
    category: str
    updated_at: date
    version: int
    audience: str
    url: str | None
    text: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ParseReport:
    slug: str
    chars: int
    headings: int
    tables: int
    warnings: tuple[str, ...] = field(default_factory=tuple)


def clean(text: str) -> str:
    """One space between words, none before punctuation (inline tags like <strong> leave stray spaces)."""
    return _SPACE_BEFORE_PUNCT.sub(r"\1", _SPACES.sub(" ", text)).strip()


# --- Tables --------------------------------------------------------------------------------------------


def table_to_markdown(grid: Sequence[Sequence[str | None]], header_rows: int) -> str:
    """A grid (merged cells as None) to Markdown rows under ONE header row.

    Multi-row headers are combined per column ("Price per agent per month / Billed annually"), so each data
    cell still says what it means once the table is cut out of its page. In later header rows a None sits
    under a cell that spans down (rowspan), so the column keeps the name from above. `dict.fromkeys` drops
    a repeated part while keeping the order.
    """
    width = max(len(row) for row in grid)
    rows = [[clean(cell or "") for cell in row] + [""] * (width - len(row)) for row in grid]
    top = rows[0]
    for col in range(1, width):
        if not top[col]:
            top[col] = top[col - 1]  # a None in the first row is the right part of a merged cell (colspan)
    header = rows[:header_rows]
    names = [" / ".join(dict.fromkeys(row[col] for row in header if row[col])) for col in range(width)]
    lines = [_md_row(names), _md_row(["---"] * width)]
    lines += [_md_row(row) for row in rows[header_rows:] if any(row)]
    return "\n".join(lines)


def _md_row(cells: Iterable[str]) -> str:
    return "| " + " | ".join(cell.replace("|", "/") for cell in cells) + " |"


# --- HTML ----------------------------------------------------------------------------------------------


def parse_html(path: Path, url_prefix: str = "/help/") -> Document:
    """A Helios article: metadata from <head>, text from <article>. html.parser is the stdlib parser: no C
    dependency, and lenient enough for hand-written pages."""
    soup = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
    meta = {m["name"]: m["content"] for m in soup.find_all("meta") if m.get("name") and m.get("content")}
    article = soup.find("article")
    if not isinstance(article, Tag):
        raise ValueError(f"{path.name}: no <article> element")
    audience = str(meta.get("helios:audience", PUBLIC))
    return Document(
        slug=path.stem,
        title=clean(soup.title.get_text()) if soup.title else path.stem,
        category=str(meta.get("helios:category", "")),
        updated_at=date.fromisoformat(str(meta["helios:updated"])),
        version=int(str(meta.get("helios:version", "1"))),
        audience=audience,
        url=f"{url_prefix}{path.stem}" if audience == PUBLIC else None,
        text="\n\n".join(_html_blocks(article)),
    )


def _html_blocks(article: Tag) -> Iterable[str]:
    for el in article.find_all(_BLOCKS):
        if el.find_parent("table") or (el.name == "p" and el.find_parent("li")):
            continue  # already emitted as part of its table or list item
        if el.name in ("h2", "h3", "h4"):
            yield f"## {clean(el.get_text())}"
        elif el.name == "table":
            yield _html_table(el)
        elif el.name in ("li", "dd"):
            yield f"- {clean(el.get_text(' '))}"
        else:
            yield clean(el.get_text(" "))


def _html_table(table: Tag) -> str:
    """Expand rowspan/colspan into a full grid (merged cells repeated as None), then render it."""
    rows = table.find_all("tr")
    grid: dict[tuple[int, int], str | None] = {}
    for r, tr in enumerate(rows):
        c = 0
        for cell in tr.find_all(["th", "td"]):
            while (r, c) in grid:
                c += 1
            span_r, span_c = int(str(cell.get("rowspan", "1"))), int(str(cell.get("colspan", "1")))
            for dr in range(span_r):
                for dc in range(span_c):
                    grid[(r + dr, c + dc)] = clean(cell.get_text(" ")) if (dr, dc) == (0, 0) else None
            c += span_c
    width = max(c for _, c in grid) + 1
    matrix = [[grid.get((r, c)) for c in range(width)] for r in range(len(rows))]
    header_rows = sum(1 for tr in rows if tr.find("th") and not tr.find("td"))
    return table_to_markdown(matrix, max(header_rows, 1))


# --- PDF -----------------------------------------------------------------------------------------------


def parse_pdf(path: Path, title: str, url_prefix: str = "/help/files/") -> Document:
    """A policy PDF, read with pypdf: the text of every page, line by line, the running footer dropped."""
    lines = [clean(line) for page in PdfReader(path).pages for line in page.extract_text().splitlines()]
    text = "\n".join(line for line in lines if line and not _PDF_FOOTER.match(line))
    return _pdf_document(path, title, text, url_prefix)


def _pdf_document(path: Path, title: str, text: str, url_prefix: str) -> Document:
    """PDFs carry no dates in their metadata, so the version and date come from the name and the first lines
    ("Effective 1 March 2026", "Last reviewed September 2026", "version 2026-06"). A PDF with no date gets a
    warning."""
    head = text[:600]
    warnings: list[str] = []
    updated = _first_date(head)
    if updated is None:
        warnings.append("no date found on the first page")
        updated = date.min
    name_version = _VERSION_IN_NAME.search(path.stem)
    return Document(
        slug=path.name,
        title=title,
        category="Policy documents",
        updated_at=updated,
        version=int(name_version.group(1)) if name_version else 1,
        audience=PUBLIC,
        url=f"{url_prefix}{path.name}",
        text=text,
        warnings=tuple(warnings),
    )


def _first_date(text: str) -> date | None:
    match = _DAY_MONTH_YEAR.search(text)
    if not match:
        year_month = _YEAR_MONTH.search(text)
        return date(int(year_month.group(1)), int(year_month.group(2)), 1) if year_month else None
    day = int(match.group(1) or 1)
    return datetime.strptime(f"{day} {match.group(2)} {match.group(3)}", "%d %B %Y").date()


# --- Corpus and report ---------------------------------------------------------------------------------


def load_corpus(articles_dir: Path, pdfs: dict[Path, str], extra_dirs: Sequence[Path] = ()) -> list[Document]:
    """Every article (public help centre plus internal folders) and every PDF (path -> title)."""
    html_files = sorted(articles_dir.glob("*.html")) + [
        p for d in extra_dirs for p in sorted(d.glob("*.html"))
    ]
    return [parse_html(p) for p in html_files] + [parse_pdf(p, t) for p, t in sorted(pdfs.items())]


def parse_report(docs: Iterable[Document]) -> list[ParseReport]:
    """Per document: how much text, how many headings and tables, and anything suspicious."""
    reports = []
    for doc in docs:
        lines = doc.text.splitlines()
        tables = sum(1 for i, line in enumerate(lines) if line.startswith("| ---") and i > 0)
        warnings = list(doc.warnings)
        if len(doc.text) < 200:
            warnings.append("very little text")
        if doc.slug.endswith(".pdf") and tables == 0 and re.search(r"\$\d", doc.text):
            warnings.append("prices but no table: was a table flattened?")
        headings = sum(1 for line in lines if line.startswith("## "))
        reports.append(ParseReport(doc.slug, len(doc.text), headings, tables, tuple(warnings)))
    return reports
