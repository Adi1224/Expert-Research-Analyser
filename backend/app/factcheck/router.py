from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .judges import default_judge
from .models import ClaimVerification, ResearchCorpus
from .verifier import ClaimVerifier, VerificationSummary, VerifierConfig, summarize

router = APIRouter(prefix="/factcheck", tags=["fact-check"])


class VerifyOptions(BaseModel):
    min_independent_sources: int = Field(default=2, ge=1, le=10)
    candidates_per_claim: int = Field(default=6, ge=1, le=20)


class VerifyRequest(BaseModel):
    corpus: ResearchCorpus
    options: VerifyOptions = Field(default_factory=VerifyOptions)


class VerifyResponse(BaseModel):
    summary: VerificationSummary
    results: list[ClaimVerification]


@router.post("/verify", response_model=VerifyResponse)
def verify(req: VerifyRequest) -> VerifyResponse:
    """Check every claim in the corpus against the other sources."""
    judge = default_judge()
    config = VerifierConfig(
        min_independent_sources=req.options.min_independent_sources,
        candidates_per_claim=req.options.candidates_per_claim,
    )
    results = ClaimVerifier(req.corpus, judge=judge, config=config).verify_all()
    return VerifyResponse(summary=summarize(results, judge.name), results=results)
