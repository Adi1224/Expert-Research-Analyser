"""Analyser backed by the real research pipeline (app.pipeline).

Maps the pipeline's claim-level output onto the dashboard's ResearchReport schema. The full,
passage-level result (sources, passages, claims with passage ids) is available from
POST /api/pipeline/research for the fact-checking and report modules.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import replace

import httpx2 as httpx
from pydantic import HttpUrl, TypeAdapter, ValidationError

from app.pipeline import PipelineSettings, ResearchInputs, ResearchPipeline, build_pipeline
from app.pipeline.models import Claim, ResearchResult
from app.schemas.research import Finding, ResearchDepth, ResearchReport, Source

PipelineFactory = Callable[[httpx.AsyncClient, PipelineSettings], ResearchPipeline]


def settings_for_depth(base: PipelineSettings, depth: ResearchDepth) -> PipelineSettings:
    match depth:
        case ResearchDepth.QUICK:
            return replace(base, max_sub_questions=2, max_web_pages=8, passages_per_question=8)
        case ResearchDepth.STANDARD:
            return replace(base, max_sub_questions=4, max_web_pages=16)
        case ResearchDepth.DEEP:
            return replace(base, max_sub_questions=6, max_web_pages=30, passages_per_question=16)


_URL = TypeAdapter(HttpUrl)
# Neutral until the fact-checking module scores sources.
DEFAULT_RELIABILITY = 0.5


class PipelineAnalyser:
    def __init__(
        self,
        settings: PipelineSettings | None = None,
        pipeline_factory: PipelineFactory = build_pipeline,
    ) -> None:
        self._settings = settings or PipelineSettings()
        self._factory = pipeline_factory

    def analyse(self, topic: str, depth: ResearchDepth) -> ResearchReport:
        # ResearchService calls this from FastAPI's threadpool, where no loop is running.
        return asyncio.run(self.run(topic, depth))

    async def run(self, topic: str, depth: ResearchDepth) -> ResearchReport:
        settings = settings_for_depth(self._settings, depth)
        async with httpx.AsyncClient() as http:
            result = await self._factory(http, settings).run(ResearchInputs(topic=topic))
        return to_report(result)


def _url(raw: str | None) -> HttpUrl | None:
    if not raw:
        return None
    try:
        return _URL.validate_python(raw)
    except ValidationError:
        return None


def claim_confidence(claim: Claim, result: ResearchResult) -> float:
    """Provisional score: more independent sources -> higher; snippet-only evidence -> lower.

    Replace with the fact-checking module's verdicts once they are available.
    """
    passages = {p.id: p for p in result.passages}
    cited = [passages[pid] for pid in claim.passage_ids if pid in passages]
    n_sources = len({p.source_id for p in cited})
    score = min(0.9, 0.45 + 0.15 * n_sources)
    if cited and all(p.location == "search snippet" for p in cited):
        score -= 0.2
    return round(max(0.1, score), 2)


def to_report(result: ResearchResult) -> ResearchReport:
    index = {s.id: i for i, s in enumerate(result.sources)}
    passages = {p.id: p for p in result.passages}
    by_id = {c.id: c for c in result.claims}
    key_ids = result.summary_claim_ids or [c.id for c in result.claims]
    findings = [
        Finding(
            statement=by_id[cid].text,
            confidence=claim_confidence(by_id[cid], result),
            source_indices=sorted(
                {
                    index[passages[pid].source_id]
                    for pid in by_id[cid].passage_ids
                    if pid in passages
                }
            ),
        )
        for cid in key_ids
    ]
    summary = result.summary_markdown or "\n\n".join(
        f.answer_markdown for f in result.findings if f.answer_markdown
    )
    if result.warnings:
        summary += "\n\n**Notes:** " + "; ".join(result.warnings)
    return ResearchReport(
        summary=summary.strip() or "No findings could be drawn from the available sources.",
        key_findings=findings,
        sources=[
            Source(title=s.title, url=_url(s.url), reliability=DEFAULT_RELIABILITY)
            for s in result.sources
        ],
    )
