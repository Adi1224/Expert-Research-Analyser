from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.factcheck.models import ClaimVerification, ResearchCorpus, SourceKind, Verdict
from app.factcheck.verifier import VerificationSummary


class SubQuestion(BaseModel):
    id: str
    question: str


class ReportRequest(BaseModel):
    topic: str = Field(min_length=1)
    title: str | None = None
    corpus: ResearchCorpus
    sub_questions: list[SubQuestion] = Field(default_factory=list)
    verifications: list[ClaimVerification] | None = Field(
        default=None,
        description="Reuse earlier fact-check results; if omitted the claims are verified now",
    )
    summary_markdown: str | None = Field(
        default=None, description="Pipeline summary, given to the writer as context"
    )


class Reference(BaseModel):
    number: int
    source_id: str
    title: str
    url: str | None = None
    publisher: str | None = None
    author: str | None = None
    published_at: date | datetime | None = None
    accessed_at: date | None = None
    kind: SourceKind = SourceKind.web
    formatted: str


class Finding(BaseModel):
    claim_id: str
    text: str
    verdict: Verdict
    confidence: float
    rationale: str
    supporting_citations: list[int] = Field(default_factory=list)
    contradicting_citations: list[int] = Field(default_factory=list)
    section: str | None = None


class ReportSection(BaseModel):
    heading: str
    body: str = Field(description="Markdown; citations appear as [n]")


class Report(BaseModel):
    title: str
    topic: str
    generated_at: datetime
    executive_summary: str
    key_insights: list[str] = Field(default_factory=list)
    sections: list[ReportSection] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    stats: VerificationSummary
    methodology: str
    references: list[Reference] = Field(default_factory=list)
    writer: str
