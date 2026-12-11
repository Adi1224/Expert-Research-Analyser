"""HTTP entry point for the pipeline: topic + optional uploads and URLs in, cited research out."""

from __future__ import annotations

from typing import Annotated

import httpx2 as httpx
from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from . import build_pipeline
from .ingest.files import UnsupportedFileError, load_upload
from .models import ResearchResult
from .pipeline import ResearchInputs
from .settings import PipelineSettings

router = APIRouter(prefix="/pipeline", tags=["pipeline"])

MAX_FILES = 10
MAX_URLS = 10


@router.post("/research", response_model=ResearchResult)
async def run_research(
    topic: Annotated[str, Form(min_length=3, max_length=500)],
    urls: Annotated[list[str] | None, Form()] = None,
    web_search: Annotated[bool, Form()] = True,
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> ResearchResult:
    settings = PipelineSettings()
    files = files or []
    urls = [u.strip() for u in (urls or []) if u.strip()]
    if len(files) > MAX_FILES or len(urls) > MAX_URLS:
        raise HTTPException(422, f"At most {MAX_FILES} files and {MAX_URLS} URLs per request")
    documents = []
    for f in files:
        data = await f.read(settings.max_download_bytes + 1)
        if len(data) > settings.max_download_bytes:
            raise HTTPException(
                413, f"{f.filename} is larger than {settings.max_download_bytes} bytes"
            )
        try:
            documents.append(load_upload(f.filename or "upload", data, f.content_type))
        except UnsupportedFileError as exc:
            raise HTTPException(415, str(exc)) from exc
        except Exception as exc:
            raise HTTPException(422, f"Could not read {f.filename}: {exc}") from exc
    async with httpx.AsyncClient() as http:
        pipeline = build_pipeline(http, settings)
        try:
            return await pipeline.run(
                ResearchInputs(topic=topic, documents=documents, urls=urls, web_search=web_search)
            )
        except RuntimeError as exc:
            raise HTTPException(422, str(exc)) from exc
