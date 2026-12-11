"""Cross-source claim verification.

For every claim:
1. Retrieve candidate passages from sources other than the one(s) it came from.
2. Ask the judge how each passage (plus the origin passages) bears on the claim.
3. Collapse sources into independent families (same domain or publisher = one family)
   so ten syndicated copies of one article count once.
4. Decide the verdict:
   - disputed   if any family contradicts it with confidence >= contradiction_threshold
   - supported  if at least `min_independent_sources` families support it
   - unverified otherwise (only its own source, or nothing decisive)
"""

from __future__ import annotations

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from pydantic import BaseModel

from .judges import EvidenceJudge, HeuristicJudge, PassageJudgement
from .models import (
    Claim,
    ClaimVerification,
    EvidenceAssessment,
    ResearchCorpus,
    Stance,
    Verdict,
)
from .retrieval import BM25Retriever, PassageRetriever
from .text import source_family


@dataclass(frozen=True)
class VerifierConfig:
    min_independent_sources: int = 2
    candidates_per_claim: int = 6
    support_threshold: float = 0.6
    contradiction_threshold: float = 0.6
    max_workers: int = 4


class VerificationSummary(BaseModel):
    total: int
    supported: int
    disputed: int
    unverified: int
    method: str


class ClaimVerifier:
    def __init__(
        self,
        corpus: ResearchCorpus,
        judge: EvidenceJudge | None = None,
        retriever: PassageRetriever | None = None,
        config: VerifierConfig | None = None,
    ) -> None:
        self.corpus = corpus
        self.judge = judge or HeuristicJudge()
        self.retriever = retriever or BM25Retriever(corpus.passages)
        self.config = config or VerifierConfig()
        self._sources = {s.id: s for s in corpus.sources}
        self._passages = {p.id: p for p in corpus.passages}
        self._family = {s.id: source_family(s.url, s.publisher, s.id) for s in corpus.sources}

    def verify_all(self, claims: list[Claim] | None = None) -> list[ClaimVerification]:
        claims = self.corpus.claims if claims is None else claims
        if self.config.max_workers <= 1 or len(claims) <= 1:
            return [self.verify(c) for c in claims]
        with ThreadPoolExecutor(max_workers=self.config.max_workers) as pool:
            return list(pool.map(self.verify, claims))

    def verify(self, claim: Claim) -> ClaimVerification:
        origin = [self._passages[pid] for pid in claim.passage_ids if pid in self._passages]
        origin_sources = {p.source_id for p in origin}
        origin_families = {self._family[s] for s in origin_sources}
        candidates = [
            p
            for p in self.retriever.search(
                claim.text, self.config.candidates_per_claim * 2, exclude_source_ids=origin_sources
            )
            # Same outlet under another source id is not independent corroboration.
            if self._family[p.source_id] not in origin_families
        ][: self.config.candidates_per_claim]

        judgements = {j.passage_id: j for j in self.judge.judge(claim, origin + candidates)}
        evidence: list[EvidenceAssessment] = []
        for p in origin + candidates:
            j = judgements.get(p.id) or PassageJudgement(
                passage_id=p.id, stance=Stance.neutral, confidence=0.0
            )
            evidence.append(
                EvidenceAssessment(
                    passage_id=p.id,
                    source_id=p.source_id,
                    stance=j.stance,
                    confidence=j.confidence,
                    quote=j.quote,
                    rationale=j.rationale,
                    is_origin=p.source_id in origin_sources,
                )
            )
        return self._decide(claim, evidence, origin_families)

    def _decide(
        self, claim: Claim, evidence: list[EvidenceAssessment], origin_families: set[str]
    ) -> ClaimVerification:
        cfg = self.config
        support: dict[str, float] = {}
        contra: dict[str, float] = {}
        for e in evidence:
            fam = self._family[e.source_id]
            if e.stance is Stance.supports and e.confidence >= cfg.support_threshold:
                support[fam] = max(support.get(fam, 0), e.confidence)
            elif e.stance is Stance.contradicts and e.confidence >= cfg.contradiction_threshold:
                contra[fam] = max(contra.get(fam, 0), e.confidence)
        # The claim came from its origin source, so that source counts as support
        # unless the judge read it as contradicting (a mis-extraction).
        for fam in origin_families:
            if fam not in contra:
                support.setdefault(fam, cfg.support_threshold)

        def ids(stance: Stance) -> list[str]:
            seen: dict[str, None] = {}
            for e in evidence:
                thr = (
                    cfg.support_threshold
                    if stance is Stance.supports
                    else cfg.contradiction_threshold
                )
                if e.stance is stance and e.confidence >= thr:
                    seen.setdefault(e.source_id)
            return list(seen)

        supporting_ids = ids(Stance.supports)
        for e in evidence:
            if (
                e.is_origin
                and self._family[e.source_id] not in contra
                and e.source_id not in supporting_ids
            ):
                supporting_ids.insert(0, e.source_id)
        independent = len(support)
        n_contra = len(contra)

        if n_contra:
            verdict = Verdict.disputed
            confidence = max(contra.values())
            rationale = (
                f"{_count(n_contra, 'independent source')} "
                f"{'contradicts' if n_contra == 1 else 'contradict'} this claim while "
                f"{independent} {'supports' if independent == 1 else 'support'} it."
            )
        elif independent >= cfg.min_independent_sources:
            verdict = Verdict.supported
            top = sorted(support.values(), reverse=True)[: cfg.min_independent_sources + 1]
            confidence = min(0.99, sum(top) / len(top) * (1 - 0.5**independent))
            rationale = (
                f"Corroborated by {independent} independent sources with no credible contradiction."
            )
        else:
            verdict = Verdict.unverified
            confidence = 0.5 if independent else 0.0
            rationale = (
                "Only its original source backs this claim; no other source confirms or refutes it."
                if independent
                else "No source in the corpus clearly backs this claim."
            )
        return ClaimVerification(
            claim_id=claim.id,
            claim_text=claim.text,
            verdict=verdict,
            confidence=round(confidence, 2),
            supporting_source_ids=supporting_ids,
            contradicting_source_ids=ids(Stance.contradicts),
            independent_support_count=independent,
            evidence=evidence,
            rationale=rationale,
        )


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def summarize(results: list[ClaimVerification], method: str) -> VerificationSummary:
    counts = Counter(r.verdict for r in results)
    return VerificationSummary(
        total=len(results),
        supported=counts[Verdict.supported],
        disputed=counts[Verdict.disputed],
        unverified=counts[Verdict.unverified],
        method=method,
    )
