"""Analyser interface and a deterministic placeholder implementation.

A real implementation (LLM-backed retrieval, summarisation, fact-checking) should satisfy the
``Analyser`` protocol so it can be swapped in through ``get_analyser`` without touching the API.
"""

from typing import Protocol

from app.schemas.research import Finding, ResearchDepth, ResearchReport, Source


class Analyser(Protocol):
    def analyse(self, topic: str, depth: ResearchDepth) -> ResearchReport: ...


_FINDINGS_BY_DEPTH = {ResearchDepth.QUICK: 1, ResearchDepth.STANDARD: 3, ResearchDepth.DEEP: 5}


class StubAnalyser:
    """Returns a predictable placeholder report. Used until a real pipeline is configured."""

    def analyse(self, topic: str, depth: ResearchDepth) -> ResearchReport:
        sources = [
            Source(title=f"Placeholder source {i + 1} on {topic}", reliability=0.5)
            for i in range(2)
        ]
        findings = [
            Finding(
                statement=f"Placeholder finding {i + 1} about {topic}.",
                confidence=0.5,
                source_indices=[i % len(sources)],
            )
            for i in range(_FINDINGS_BY_DEPTH[depth])
        ]
        return ResearchReport(
            summary=f"Placeholder summary for '{topic}'. No analysis pipeline is configured yet.",
            key_findings=findings,
            sources=sources,
        )
