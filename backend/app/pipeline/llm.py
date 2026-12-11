"""Claude calls: planning sub-questions and writing cited answers.

Grounding works through the Messages API's native citations. Each source is
sent as a custom-content document whose content blocks are our passages, in
order. Claude's citations then come back as (document_index, block range),
which maps one-to-one onto passage ids. A claim is therefore linked to the
exact passages Claude quoted, not to a guess made after the fact.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import anthropic
from anthropic.types.beta import BetaMessageParam
from pydantic import BaseModel, Field

from .models import Passage, Source

FALLBACK_BETA = "server-side-fallback-2026-07-01"
Effort = Literal["low", "medium", "high", "xhigh", "max"]


class LLMRefusalError(RuntimeError):
    pass


# ---------------------------------------------------------------- planning


class PlannedSubQuestion(BaseModel):
    question: str = Field(description="A focused, answerable research question")
    rationale: str = Field(description="Why this question matters for the topic, one sentence")
    search_queries: list[str] = Field(description="1-3 web search queries, keyword style")


class ResearchPlan(BaseModel):
    sub_questions: list[PlannedSubQuestion]


PLANNER_SYSTEM = """You are the planning stage of a research assistant.
Break the user's topic into distinct sub-questions that together cover it: definitions and \
background, current state and key evidence, competing views or controversies, and implications \
or open questions, as relevant to the topic. Avoid overlap between sub-questions. For each, \
write short keyword-style web search queries that would find primary or authoritative sources."""


# ---------------------------------------------------------------- answering


@dataclass
class CitationSpan:
    document_index: int
    start_block_index: int
    end_block_index: int  # exclusive
    cited_text: str = ""


@dataclass
class AnswerSegment:
    text: str
    citations: list[CitationSpan] = field(default_factory=list)


@dataclass
class SourceBundle:
    """One document sent to Claude: a source and the passages chosen from it."""

    source: Source
    passages: list[Passage]


ANSWER_SYSTEM = """You are the analysis stage of a research assistant. Answer the question using \
only the provided documents. Every factual sentence must be supported by a citation to the \
documents. If sources disagree, say so and cite each side. If the documents do not contain enough \
evidence to answer part of the question, say plainly what is missing rather than filling the gap \
from memory. Write concise, well-organised prose in Markdown (short paragraphs or bullet \
points), no preamble."""

SUMMARY_SYSTEM = """You are the synthesis stage of a research assistant. Using only the provided \
documents, write an executive summary of the research topic: the key findings, notable trends, \
points of disagreement, and the main gaps in the evidence. Every factual sentence must be \
supported by a citation. Write 3-6 short paragraphs or bullets of Markdown, no preamble."""


def build_documents(bundles: list[SourceBundle]) -> list[dict[str, Any]]:
    docs: list[dict[str, Any]] = []
    for b in bundles:
        context_bits = [f"Source type: {b.source.kind.value}"]
        if b.source.url:
            context_bits.append(f"URL: {b.source.url}")
        if b.source.publisher:
            context_bits.append(f"Publisher: {b.source.publisher}")
        if b.source.published_at:
            context_bits.append(f"Published: {b.source.published_at.date().isoformat()}")
        docs.append(
            {
                "type": "document",
                "source": {
                    "type": "content",
                    "content": [
                        {
                            "type": "text",
                            "text": (f"[{p.location}] " if p.location else "") + p.text,
                        }
                        for p in b.passages
                    ],
                },
                "title": b.source.title[:500],
                "context": "; ".join(context_bits),
                "citations": {"enabled": True},
            }
        )
    return docs


def segments_from_content(content: list[Any]) -> list[AnswerSegment]:
    """Turn response content blocks into text segments with block-range citations."""
    segments: list[AnswerSegment] = []
    for block in content:
        if getattr(block, "type", None) != "text":
            continue  # thinking, fallback markers, etc.
        spans: list[CitationSpan] = []
        for c in getattr(block, "citations", None) or []:
            if getattr(c, "type", None) != "content_block_location":
                continue
            spans.append(
                CitationSpan(
                    document_index=c.document_index,
                    start_block_index=c.start_block_index,
                    end_block_index=c.end_block_index,
                    cited_text=c.cited_text or "",
                )
            )
        segments.append(AnswerSegment(text=block.text, citations=spans))
    return segments


class LLM(Protocol):
    async def plan(self, topic: str, max_questions: int) -> list[PlannedSubQuestion]: ...
    async def answer(self, question: str, bundles: list[SourceBundle]) -> list[AnswerSegment]: ...
    async def summarise(self, topic: str, bundles: list[SourceBundle]) -> list[AnswerSegment]: ...


class ClaudeLLM:
    def __init__(
        self, client: anthropic.AsyncAnthropic | None = None, model: str = "claude-opus-5-5"
    ) -> None:
        self.client = client or anthropic.AsyncAnthropic()
        self.model = model

    async def plan(self, topic: str, max_questions: int) -> list[PlannedSubQuestion]:
        response = await self.client.beta.messages.parse(
            model=self.model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={"effort": "medium"},
            system=PLANNER_SYSTEM,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Topic: {topic}\n\nReturn between 2 and {max_questions} sub-questions."
                    ),
                }
            ],
            output_format=ResearchPlan,
        )
        self._check(response)
        plan = response.parsed_output
        if plan is None:
            raise RuntimeError("Planner returned no structured output")
        return plan.sub_questions[:max_questions]

    async def answer(self, question: str, bundles: list[SourceBundle]) -> list[AnswerSegment]:
        return await self._cited(ANSWER_SYSTEM, f"Question: {question}", bundles, effort="high")

    async def summarise(self, topic: str, bundles: list[SourceBundle]) -> list[AnswerSegment]:
        return await self._cited(SUMMARY_SYSTEM, f"Research topic: {topic}", bundles, effort="high")

    async def _cited(
        self, system: str, prompt: str, bundles: list[SourceBundle], effort: Effort
    ) -> list[AnswerSegment]:
        if not bundles:
            return []
        # Documents first, question last: better grounding on long inputs.
        content: list[Any] = [*build_documents(bundles), {"type": "text", "text": prompt}]
        messages: list[BetaMessageParam] = [{"role": "user", "content": content}]
        response = await self.client.beta.messages.create(
            model=self.model,
            max_tokens=16000,
            betas=[FALLBACK_BETA],
            fallbacks="default",
            output_config={"effort": effort},
            system=system,
            messages=messages,
        )
        self._check(response)
        return segments_from_content(response.content)

    @staticmethod
    def _check(response: Any) -> None:
        if getattr(response, "stop_reason", None) == "refusal":
            details = getattr(response, "stop_details", None)
            category = getattr(details, "category", None) if details else None
            raise LLMRefusalError(
                f"Claude declined this request (category: {category or 'unspecified'})"
            )
