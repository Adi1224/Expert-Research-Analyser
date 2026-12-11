from __future__ import annotations

import re
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response

from .builder import build_report
from .models import Report, ReportRequest
from .render import to_html, to_json, to_markdown
from .writers import TemplateWriter

router = APIRouter(prefix="/reports", tags=["reports"])

_SAMPLE = Path(__file__).parent / "samples" / "heat_pumps.json"


class ExportFormat(StrEnum):
    markdown = "markdown"
    html = "html"
    json = "json"


_EXPORTERS = {
    ExportFormat.markdown: (to_markdown, "text/markdown; charset=utf-8", "md"),
    ExportFormat.html: (to_html, "text/html; charset=utf-8", "html"),
    ExportFormat.json: (to_json, "application/json", "json"),
}


@router.post("", response_model=Report)
async def create_report(req: ReportRequest) -> Report:
    """Verify the corpus claims (unless results are supplied) and build a cited report."""
    return await run_in_threadpool(build_report, req)


@cache
def _sample_request() -> ReportRequest:
    return ReportRequest.model_validate_json(_SAMPLE.read_text())


@router.get("/sample", response_model=Report)
def sample_report() -> Report:
    """A report built from a small fictional corpus, offline, for the dashboard demo."""
    from app.factcheck.judges import HeuristicJudge

    return build_report(_sample_request(), writer=TemplateWriter(), judge=HeuristicJudge())


@router.post("/export")
def export_report(
    report: Report, format: Annotated[ExportFormat, Query()] = ExportFormat.markdown
) -> Response:
    render, media_type, ext = _EXPORTERS[format]
    slug = re.sub(r"[^a-z0-9]+", "-", report.title.lower()).strip("-")[:60] or "report"
    return Response(
        content=render(report),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{slug}.{ext}"'},
    )
