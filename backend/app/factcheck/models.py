"""Data contract shared by the research pipeline, the fact-checker and the report builder.

The pipeline produces Sources, Passages (chunks of a source) and Claims (statements it
extracted, each pointing at the passages it came from). The fact-checker turns each
Claim into a ClaimVerification. The report builder consumes all of it.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class SourceKind(StrEnum):
    web = "web"
    pdf = "pdf"
    docx = "docx"
    url = "url"
    text = "text"
    other = "other"


class Source(BaseModel):
    id: str
    title: str
    url: str | None = None
    publisher: str | None = None
    author: str | None = None
    published_at: date | datetime | None = None
    accessed_at: date | None = None
    kind: SourceKind = SourceKind.web


class Passage(BaseModel):
    id: str
    source_id: str
    text: str
    location: str | None = Field(
        default=None, description="Page, section or anchor within the source"
    )


class Claim(BaseModel):
    id: str
    text: str
    passage_ids: list[str] = Field(
        default_factory=list, description="Passages the claim was extracted from"
    )
    sub_question_id: str | None = Field(
        default=None, description="Sub-question the claim answers; used to group report sections"
    )


class Verdict(StrEnum):
    supported = "supported"
    disputed = "disputed"
    unverified = "unverified"


class Stance(StrEnum):
    supports = "supports"
    contradicts = "contradicts"
    neutral = "neutral"


class EvidenceAssessment(BaseModel):
    """How one passage bears on one claim."""

    passage_id: str
    source_id: str
    stance: Stance
    confidence: float = Field(ge=0.0, le=1.0)
    quote: str | None = Field(default=None, description="The span of the passage that matters")
    rationale: str | None = None
    is_origin: bool = Field(default=False, description="Passage the claim was extracted from")


class ClaimVerification(BaseModel):
    claim_id: str
    claim_text: str
    verdict: Verdict
    confidence: float = Field(ge=0.0, le=1.0)
    supporting_source_ids: list[str] = Field(default_factory=list)
    contradicting_source_ids: list[str] = Field(default_factory=list)
    independent_support_count: int = 0
    evidence: list[EvidenceAssessment] = Field(default_factory=list)
    rationale: str


class ResearchCorpus(BaseModel):
    """Everything the pipeline gathered for one topic."""

    sources: list[Source]
    passages: list[Passage]
    claims: list[Claim] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check_references(self) -> ResearchCorpus:
        source_ids = {s.id for s in self.sources}
        if len(source_ids) != len(self.sources):
            raise ValueError("source ids must be unique")
        passage_ids = {p.id for p in self.passages}
        if len(passage_ids) != len(self.passages):
            raise ValueError("passage ids must be unique")
        for p in self.passages:
            if p.source_id not in source_ids:
                raise ValueError(f"passage {p.id!r} points at unknown source {p.source_id!r}")
        for c in self.claims:
            missing = [pid for pid in c.passage_ids if pid not in passage_ids]
            if missing:
                raise ValueError(f"claim {c.id!r} points at unknown passages {missing}")
        return self
