"""Load uploaded files (PDF, DOCX, plain text / markdown) into Documents."""

from __future__ import annotations

import io
from pathlib import PurePath

from ..ids import short_hash
from ..models import Document, Source, SourceKind


class UnsupportedFileError(ValueError):
    pass


def load_upload(filename: str, data: bytes, content_type: str | None = None) -> Document:
    ext = PurePath(filename).suffix.lower()
    ct = (content_type or "").split(";")[0].strip().lower()
    if ext == ".pdf" or ct == "application/pdf":
        return load_pdf(data, title=filename)
    if ext == ".docx" or ct == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return load_docx(data, title=filename)
    if ext in {".txt", ".md", ".markdown"} or ct.startswith("text/"):
        return load_text(data, title=filename)
    raise UnsupportedFileError(f"Unsupported file type for {filename!r}: use PDF, DOCX, TXT or MD")


def load_pdf(data: bytes, title: str, url: str | None = None, kind: SourceKind = SourceKind.pdf) -> Document:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    meta_title = None
    try:
        meta_title = reader.metadata.title if reader.metadata else None
    except Exception:  # noqa: BLE001 - malformed metadata should not block the text
        meta_title = None
    sections: list[tuple[str | None, str]] = []
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        if text.strip():
            sections.append((f"p. {i}", text))
    source = Source(id=f"src_{short_hash(data)}", title=meta_title or title, url=url, kind=kind)
    return Document(source=source, sections=sections)


def load_docx(data: bytes, title: str) -> Document:
    import docx

    d = docx.Document(io.BytesIO(data))
    sections: list[tuple[str | None, str]] = []
    heading: str | None = None
    buf: list[str] = []

    def flush() -> None:
        if buf:
            sections.append((heading, "\n\n".join(buf)))
            buf.clear()

    for para in d.paragraphs:
        text = para.text.strip()
        if not text:
            continue
        style = (para.style.name if para.style is not None else "") or ""
        if style.lower().startswith("heading") or style.lower() == "title":
            flush()
            heading = text
        else:
            buf.append(text)
    flush()
    for t_i, table in enumerate(d.tables, start=1):
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        if rows:
            sections.append((f"table {t_i}", "\n".join(rows)))
    core_title = d.core_properties.title or None
    source = Source(id=f"src_{short_hash(data)}", title=core_title or title, kind=SourceKind.docx)
    return Document(source=source, sections=sections)


def load_text(data: bytes, title: str) -> Document:
    text = data.decode("utf-8", errors="replace")
    source = Source(id=f"src_{short_hash(data)}", title=title, kind=SourceKind.text)
    return Document(source=source, sections=[(None, text)])
