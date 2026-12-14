"""Split documents into chunks: the unit that is embedded, searched and quoted in the prompt.

Two strategies. Fixed-size windows with overlap are simple and ignore the document's shape, so a chunk can
start mid-sentence and a table row can lose its header. Splitting by structure (one chunk per `## ` section,
long sections cut on line boundaries) keeps one topic per chunk and a table's header with its rows. Every
chunk carries its document's metadata, so filters, citations and conflict resolution never need the
document again.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from helios_rag.parse import Document


@dataclass(frozen=True)
class Chunk:
    id: str
    doc_slug: str
    title: str
    category: str
    version: int
    updated_at: date
    url: str | None
    section: str
    audience: str
    text: str

    @property
    def embed_text(self) -> str:
        """What gets embedded and keyword-indexed: the title and section name add words the body lacks."""
        return f"{self.title}\n{self.section}\n{self.text}"


def _chunk(doc: Document, n: int, section: str, text: str) -> Chunk:
    return Chunk(
        id=f"{doc.slug}#{n}",
        doc_slug=doc.slug,
        title=doc.title,
        category=doc.category,
        version=doc.version,
        updated_at=doc.updated_at,
        url=doc.url,
        section=section,
        audience=doc.audience,
        text=text,
    )


def chunk_fixed(doc: Document, size: int = 800, overlap: int = 200) -> list[Chunk]:
    """Windows of `size` characters, each starting `size - overlap` after the last, so a sentence cut at one
    window's end is whole in the next. O(n) in the document length."""
    if not 0 <= overlap < size:
        raise ValueError("overlap must be at least 0 and smaller than size")
    step = size - overlap
    starts = range(0, max(len(doc.text) - overlap, 1), step)
    return [_chunk(doc, n, "", doc.text[start : start + size]) for n, start in enumerate(starts)]


def chunk_by_structure(doc: Document, max_chars: int = 1200) -> list[Chunk]:
    """One chunk per heading section; a section longer than `max_chars` is cut between lines, and a table's
    header row is repeated at the top of every piece that continues it."""
    chunks: list[Chunk] = []
    for section, body in _sections(doc.text):
        for piece in _pack(body, max_chars):
            chunks.append(_chunk(doc, len(chunks), section, piece))
    return chunks


def _sections(text: str) -> Iterator[tuple[str, str]]:
    heading = ""
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if any(lines):
                yield heading, "\n".join(lines).strip()
            heading, lines = line[3:], []
        else:
            lines.append(line)
    if any(lines):
        yield heading, "\n".join(lines).strip()


def _pack(body: str, max_chars: int) -> Iterator[str]:
    piece: list[str] = []
    table_header: list[str] = []
    for line in body.splitlines():
        if line.startswith("| ---"):
            table_header = [piece[-1], line] if piece else []
        elif not line.startswith("|"):
            table_header = []
        if piece and sum(len(p) + 1 for p in piece) + len(line) > max_chars:
            yield "\n".join(piece).strip()
            piece = list(table_header) if line.startswith("|") else []
        piece.append(line)
    if any(piece):
        yield "\n".join(piece).strip()
