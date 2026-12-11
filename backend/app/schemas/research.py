"""Request and response models for research jobs."""

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field, HttpUrl


class ResearchStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"


class ResearchDepth(StrEnum):
    QUICK = "quick"
    STANDARD = "standard"
    DEEP = "deep"


class ResearchRequest(BaseModel):
    topic: str = Field(
        min_length=3, max_length=500, description="The topic or question to research."
    )
    depth: ResearchDepth = ResearchDepth.STANDARD


class Source(BaseModel):
    title: str
    url: HttpUrl | None = None
    reliability: float = Field(ge=0.0, le=1.0, description="Estimated source reliability, 0 to 1.")


class Finding(BaseModel):
    statement: str
    confidence: float = Field(ge=0.0, le=1.0)
    source_indices: list[int] = Field(
        default_factory=list, description="Indices into the report's sources list."
    )


class ResearchReport(BaseModel):
    summary: str
    key_findings: list[Finding]
    sources: list[Source]


class ResearchJob(BaseModel):
    id: UUID
    topic: str
    depth: ResearchDepth
    status: ResearchStatus
    created_at: datetime
    report: ResearchReport | None = None
    error: str | None = None
