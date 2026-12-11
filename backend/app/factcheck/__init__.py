"""Cross-source claim verification."""

from .models import Claim, ClaimVerification, Passage, ResearchCorpus, Source, Verdict
from .verifier import ClaimVerifier, VerifierConfig

__all__ = [
    "Claim",
    "ClaimVerification",
    "ClaimVerifier",
    "Passage",
    "ResearchCorpus",
    "Source",
    "Verdict",
    "VerifierConfig",
]
