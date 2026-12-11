"""Pipeline settings, read from environment variables (prefix RESEARCH_ for tuning)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    return int(raw) if raw else default


@dataclass(frozen=True)
class PipelineSettings:
    brave_api_key: str | None = field(
        default_factory=lambda: os.environ.get("BRAVE_SEARCH_API_KEY")
    )
    model: str = field(default_factory=lambda: os.environ.get("RESEARCH_MODEL", "claude-opus-5-5"))
    max_sub_questions: int = field(default_factory=lambda: _int("RESEARCH_MAX_SUB_QUESTIONS", 5))
    results_per_query: int = field(default_factory=lambda: _int("RESEARCH_RESULTS_PER_QUERY", 5))
    max_web_pages: int = field(default_factory=lambda: _int("RESEARCH_MAX_WEB_PAGES", 20))
    passages_per_question: int = field(
        default_factory=lambda: _int("RESEARCH_PASSAGES_PER_QUESTION", 12)
    )
    chunk_chars: int = field(default_factory=lambda: _int("RESEARCH_CHUNK_CHARS", 1200))
    chunk_overlap_chars: int = field(
        default_factory=lambda: _int("RESEARCH_CHUNK_OVERLAP_CHARS", 200)
    )
    fetch_timeout_s: float = 15.0
    max_download_bytes: int = 10 * 1024 * 1024
    concurrency: int = field(default_factory=lambda: _int("RESEARCH_CONCURRENCY", 4))
