"""Core research pipeline: plan, gather, index, analyse with cited claims."""

from __future__ import annotations

import anthropic
import httpx2 as httpx

from .ingest.web import PageFetcher
from .llm import ClaudeLLM
from .models import Claim, Passage, ResearchResult, Source, SourceKind, SubQuestion
from .pipeline import ResearchInputs, ResearchPipeline
from .search import BraveSearch
from .settings import PipelineSettings

__all__ = [
    "Claim",
    "Passage",
    "PipelineSettings",
    "ResearchInputs",
    "ResearchPipeline",
    "ResearchResult",
    "Source",
    "SourceKind",
    "SubQuestion",
    "build_pipeline",
]


def build_pipeline(
    http: httpx.AsyncClient,
    settings: PipelineSettings | None = None,
    anthropic_client: anthropic.AsyncAnthropic | None = None,
) -> ResearchPipeline:
    """Wire the default pipeline: Claude + Brave Search (when a key is set) + page fetcher."""
    s = settings or PipelineSettings()
    search = BraveSearch(s.brave_api_key, http) if s.brave_api_key else None
    return ResearchPipeline(
        llm=ClaudeLLM(anthropic_client, model=s.model),
        search=search,
        fetcher=PageFetcher(http, timeout_s=s.fetch_timeout_s, max_bytes=s.max_download_bytes),
        settings=s,
    )
