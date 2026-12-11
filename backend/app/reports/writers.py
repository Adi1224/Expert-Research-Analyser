"""Writers draft the prose of a report from verified claims.

They cite only with `[[S:source_id]]` markers; the builder turns those into numbered
citations and drops any id that is not in the corpus.
"""

from __future__ import annotations

import json
import logging
import os
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from app.factcheck.models import ClaimVerification, ResearchCorpus, Verdict

from .models import SubQuestion

log = logging.getLogger(__name__)


class DraftSection(BaseModel):
    heading: str
    body: str


class Draft(BaseModel):
    title: str
    executive_summary: str
    key_insights: list[str] = Field(default_factory=list)
    sections: list[DraftSection] = Field(default_factory=list)


class ReportWriter(Protocol):
    name: str

    def write(
        self,
        topic: str,
        corpus: ResearchCorpus,
        verifications: list[ClaimVerification],
        sub_questions: list[SubQuestion],
        summary_markdown: str | None,
    ) -> Draft: ...


def _cite(ids: list[str]) -> str:
    return f" [[S:{','.join(ids)}]]" if ids else ""


def _n(count: int, noun: str) -> str:
    return f"{count} {noun}{'' if count == 1 else 's'}"


def _lower_first(text: str) -> str:
    # Keep acronyms and proper nouns like "EU" or "NASA" intact.
    if len(text) > 1 and text[0].isupper() and not text[1].isupper():
        return text[0].lower() + text[1:]
    return text


def _sentence(text: str) -> str:
    text = text.strip()
    return text if text.endswith((".", "!", "?")) else text + "."


class TemplateWriter:
    """Deterministic writer: no model call, assembles prose from the verdicts."""

    name = "template"

    def write(
        self,
        topic: str,
        corpus: ResearchCorpus,
        verifications: list[ClaimVerification],
        sub_questions: list[SubQuestion],
        summary_markdown: str | None,
    ) -> Draft:
        claims = {c.id: c for c in corpus.claims}
        supported = sorted(
            (v for v in verifications if v.verdict is Verdict.supported),
            key=lambda v: -v.confidence,
        )
        disputed = [v for v in verifications if v.verdict is Verdict.disputed]
        unverified = [v for v in verifications if v.verdict is Verdict.unverified]

        def verb(n: int) -> str:
            return "is" if n == 1 else "are"

        lead = (
            f'This report examines "{topic.strip().rstrip(".")}" using '
            f"{_n(len(corpus.sources), 'source')}. Of {_n(len(verifications), 'key claim')}, "
            f"{len(supported)} {verb(len(supported))} corroborated by independent sources, "
            f"{len(disputed)} {verb(len(disputed))} disputed and "
            f"{len(unverified)} could not be verified."
        )
        body = " ".join(
            _sentence(v.claim_text) + _cite(v.supporting_source_ids) for v in supported[:3]
        )
        summary = f"{lead}\n\n{body}".strip()
        if disputed:
            summary += (
                f"\n\nSources disagree on {_n(len(disputed), 'point')}, "
                "flagged as disputed in the fact-check below."
            )

        insights = [_sentence(v.claim_text) + _cite(v.supporting_source_ids) for v in supported[:5]]

        sections: list[DraftSection] = []
        questions = {q.id: q.question for q in sub_questions}
        grouped: dict[str | None, list[ClaimVerification]] = {}
        for v in verifications:
            grouped.setdefault(
                claims[v.claim_id].sub_question_id if v.claim_id in claims else None, []
            ).append(v)
        for qid, items in grouped.items():
            lines = []
            for v in items:
                if v.verdict is Verdict.supported:
                    lines.append(_sentence(v.claim_text) + _cite(v.supporting_source_ids))
                elif v.verdict is Verdict.disputed:
                    lines.append(
                        "Some sources report that "
                        f"{_lower_first(v.claim_text.rstrip('.'))}"
                        f"{_cite(v.supporting_source_ids)}, "
                        f"but others disagree{_cite(v.contradicting_source_ids)}."
                    )
            if lines:
                heading = questions.get(qid or "", "Analysis") if qid else "Analysis"
                sections.append(DraftSection(heading=heading, body=" ".join(lines)))
        return Draft(
            title=f"Research report: {topic}",
            executive_summary=summary,
            key_insights=insights,
            sections=sections,
        )


_SYSTEM = """You write rigorous research reports from fact-checked claims.
Rules:
- Use ONLY the claims and sources provided. Never add facts from your own knowledge.
- Cite every factual sentence with markers like [[S:source_id]] or [[S:id1,id2]] using the
  given source ids, placed at the end of the sentence before the period is fine.
- State "supported" claims plainly. Present "disputed" claims as contested and cite both sides.
  Do not state "unverified" claims as fact; mention them only as open questions, if at all.
- Executive summary: 2 short paragraphs. Key insights: 3 to 6 one-sentence trends or findings.
  Sections: one per sub-question when given, otherwise group by theme; 1 to 3 paragraphs each.
- Plain, precise language. No marketing tone, no headings inside bodies."""

_SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "executive_summary": {"type": "string"},
        "key_insights": {"type": "array", "items": {"type": "string"}},
        "sections": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"heading": {"type": "string"}, "body": {"type": "string"}},
                "required": ["heading", "body"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["title", "executive_summary", "key_insights", "sections"],
    "additionalProperties": False,
}


class ClaudeWriter:
    name = "claude"

    def __init__(
        self, client: object | None = None, model: str = "claude-opus-5-5", effort: str = "medium"
    ) -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self._client = client
        self.model = model
        self.effort = effort
        self._fallback = TemplateWriter()

    def write(
        self,
        topic: str,
        corpus: ResearchCorpus,
        verifications: list[ClaimVerification],
        sub_questions: list[SubQuestion],
        summary_markdown: str | None,
    ) -> Draft:
        claims = {c.id: c for c in corpus.claims}
        payload = {
            "topic": topic,
            "sources": [
                {"id": s.id, "title": s.title, "publisher": s.publisher} for s in corpus.sources
            ],
            "sub_questions": [q.model_dump() for q in sub_questions],
            "claims": [
                {
                    "text": v.claim_text,
                    "verdict": v.verdict.value,
                    "supporting_source_ids": v.supporting_source_ids,
                    "contradicting_source_ids": v.contradicting_source_ids,
                    "sub_question_id": claims[v.claim_id].sub_question_id
                    if v.claim_id in claims
                    else None,
                }
                for v in verifications
            ],
        }
        content = f"<research>{json.dumps(payload, default=str)}</research>"
        if summary_markdown:
            content += f"\n<pipeline_summary>{summary_markdown}</pipeline_summary>"
        try:
            with self._client.beta.messages.stream(  # type: ignore[attr-defined]
                model=self.model,
                max_tokens=32000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=_SYSTEM,
                output_config={
                    "effort": self.effort,
                    "format": {"type": "json_schema", "schema": _SCHEMA},
                },
                messages=[{"role": "user", "content": content}],
            ) as stream:
                response = stream.get_final_message()
            if response.stop_reason in ("refusal", "max_tokens"):
                raise RuntimeError(f"writer stopped with {response.stop_reason}")
            text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
            return Draft.model_validate_json(text)
        except (RuntimeError, ValidationError, ValueError) as exc:
            log.warning("Claude writer failed (%s); using template writer", exc)
            return self._fallback.write(
                topic, corpus, verifications, sub_questions, summary_markdown
            )


def default_writer() -> ReportWriter:
    choice = os.getenv("REPORT_WRITER", "auto").lower()
    if choice == "template":
        return TemplateWriter()
    if choice == "claude" or os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        try:
            return ClaudeWriter(model=os.getenv("REPORT_MODEL", "claude-opus-5-5"))
        except Exception:
            log.exception("falling back to template writer")
    return TemplateWriter()
