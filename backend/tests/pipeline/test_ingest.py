import io

import docx
import pytest
from reportlab.pdfgen import canvas

from app.pipeline.ingest.files import UnsupportedFileError, load_upload
from app.pipeline.ingest.web import UnsafeURLError, assert_public_url, html_to_document
from app.pipeline.models import SourceKind


def _pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, "First page about coral reefs.")
    c.showPage()
    c.drawString(72, 720, "Second page about ocean warming.")
    c.save()
    return buf.getvalue()


def test_pdf_pages_become_located_sections():
    data = _pdf()
    doc = load_upload("reefs.pdf", data)
    assert doc.source.kind is SourceKind.pdf
    assert [loc for loc, _ in doc.sections] == ["p. 1", "p. 2"]
    assert "ocean warming" in doc.sections[1][1]
    assert load_upload("reefs.pdf", data).source.id == doc.source.id  # content-addressed


def test_docx_sections_follow_headings():
    d = docx.Document()
    d.add_heading("Background", level=1)
    d.add_paragraph("Reefs cover less than one percent of the ocean floor.")
    d.add_heading("Threats", level=1)
    d.add_paragraph("Bleaching events are becoming more frequent.")
    buf = io.BytesIO()
    d.save(buf)
    doc = load_upload("notes.docx", buf.getvalue())
    assert doc.source.kind is SourceKind.docx
    assert [loc for loc, _ in doc.sections] == ["Background", "Threats"]


def test_text_and_unsupported():
    assert load_upload("a.md", b"# hi\n\nbody").sections[0][1].startswith("# hi")
    with pytest.raises(UnsupportedFileError):
        load_upload("a.exe", b"MZ")


def test_html_extraction_drops_chrome_and_reads_metadata():
    html = """<html><head><title>Reef report</title>
    <meta property="og:site_name" content="Ocean Institute">
    <meta property="article:published_time" content="2025-03-01T10:00:00Z"></head>
    <body><nav>Home | About</nav><article><h2>Findings</h2>
    <p>Coral cover declined by fourteen percent between 2009 and 2018.</p>
    <script>evil()</script></article><footer>(c) footer text here</footer></body></html>"""
    doc = html_to_document(html, "https://ex.org/r", SourceKind.web)
    assert doc.source.title == "Reef report"
    assert doc.source.publisher == "Ocean Institute"
    assert doc.source.published_at is not None
    assert doc.source.published_at.year == 2025
    assert doc.sections == [
        ("Findings", "Coral cover declined by fourteen percent between 2009 and 2018.")
    ]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "url", ["http://127.0.0.1/x", "http://localhost:8000", "file:///etc/passwd", "http://10.0.0.5/"]
)
async def test_ssrf_guard_rejects_private_targets(url):
    with pytest.raises(UnsafeURLError):
        await assert_public_url(url)
