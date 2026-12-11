"""Data contract for the research pipeline.

Source / Passage / Claim follow the shape agreed with the fact-checking and
report modules: every Claim points at the exact Passage ids it was drawn from,
so downstream code can verify it and render numbered citations.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class SourceKind(StrEnum):
    web = "web"  # found by web search
    pdf = "pdf"  # uploaded PDF
    docx = "docx"  # uploaded Word document
    url = "url"  # URL supplied by the user
    text = "text"  # uploaded plain text / markdown


class Source(BaseModel):
    id: str
    title: str
    url: str | None = None
    publisher: str | None = None
    published_at: datetime | None = None
    kind: SourceKind


class Passage(BaseModel):
    id: str
    source_id: str
    text: str
    location: str | None = Field(default=None, description="Page or section, e.g. 'p. 4'")


class Claim(BaseModel):
    id: str
    text: str
    passage_ids: list[str]
    sub_question_id: str | None = None
    # Exact sentences Claude quoted from the passages when making the claim.
    cited_text: list[str] = Field(default_factory=list)


class SubQuestion(BaseModel):
    id: str
    question: str
    rationale: str = ""
    search_queries: list[str] = Field(default_factory=list)


class SubQuestionFinding(BaseModel):
    sub_question_id: str
    answer_markdown: str
    claim_ids: list[str]


class ResearchResult(BaseModel):
    topic: str
    sub_questions: list[SubQuestion]
    sources: list[Source]
    passages: list[Passage]
    claims: list[Claim]
    findings: list[SubQuestionFinding]
    summary_markdown: str
    summary_claim_ids: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class Document(BaseModel):
    """A loaded, not yet chunked, source with its text split into sections."""

    source: Source
    sections: list[tuple[str | None, str]]  # (location, text)
