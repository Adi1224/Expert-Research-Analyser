"""Judges decide how each candidate passage bears on a claim.

`ClaudeJudge` asks Claude for a stance per passage with a strict JSON schema.
`HeuristicJudge` is an offline fallback (lexical overlap plus negation and number
mismatch). It is used in tests and when no Anthropic credentials are configured; it is
deliberately conservative, so it leans towards "neutral" and therefore "unverified".
"""

from __future__ import annotations

import json
import logging
import os
from typing import Protocol

from pydantic import BaseModel, Field, ValidationError

from .models import Claim, Passage, Stance
from .text import content_terms, has_negation, numbers

log = logging.getLogger(__name__)

DEFAULT_MODEL = "claude-opus-5-5"


class PassageJudgement(BaseModel):
    passage_id: str
    stance: Stance
    confidence: float = Field(ge=0.0, le=1.0)
    quote: str | None = None
    rationale: str | None = None


class EvidenceJudge(Protocol):
    name: str

    def judge(self, claim: Claim, passages: list[Passage]) -> list[PassageJudgement]: ...


class HeuristicJudge:
    name = "heuristic"

    def __init__(self, support_threshold: float = 0.5) -> None:
        self.support_threshold = support_threshold

    def judge(self, claim: Claim, passages: list[Passage]) -> list[PassageJudgement]:
        claim_terms = content_terms(claim.text)
        claim_neg = has_negation(claim.text)
        claim_nums = numbers(claim.text)
        out = []
        for p in passages:
            terms = content_terms(p.text)
            coverage = len(claim_terms & terms) / len(claim_terms) if claim_terms else 0.0
            stance, conf, why = (
                Stance.neutral,
                round(1 - coverage, 2),
                "Passage does not address the claim closely.",
            )
            if coverage >= self.support_threshold:
                p_nums = numbers(p.text)
                number_clash = bool(claim_nums) and bool(p_nums) and not (claim_nums & p_nums)
                if has_negation(p.text) != claim_neg:
                    stance, why = Stance.contradicts, "Same subject, opposite polarity."
                elif number_clash:
                    stance, why = Stance.contradicts, "Same subject, different figures."
                else:
                    stance, why = Stance.supports, "Passage restates the claim's key terms."
                conf = round(min(0.9, 0.4 + coverage * 0.5), 2)
            out.append(
                PassageJudgement(passage_id=p.id, stance=stance, confidence=conf, rationale=why)
            )
        return out


_SYSTEM = """You are a meticulous fact-checker. For one claim and a numbered set of passages, \
decide for EACH passage whether it supports the claim, contradicts it, or is neutral.

- "supports": the passage states the claim or something that clearly entails it.
- "contradicts": the passage states something incompatible with the claim (different figure, \
opposite finding, the claim is called false or outdated).
- "neutral": related but not decisive, or off-topic. Prefer neutral when unsure.
Judge only from the passage text, never from your own knowledge. Quote the exact decisive span \
(at most 40 words) from the passage. Confidence is your probability that the stance is right."""

_SCHEMA = {
    "type": "object",
    "properties": {
        "judgements": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "passage_id": {"type": "string"},
                    "stance": {"type": "string", "enum": [s.value for s in Stance]},
                    "confidence": {"type": "number"},
                    "quote": {"type": "string"},
                    "rationale": {"type": "string"},
                },
                "required": ["passage_id", "stance", "confidence", "quote", "rationale"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["judgements"],
    "additionalProperties": False,
}


class ClaudeJudge:
    """One request per claim, judging all of its candidate passages together."""

    name = "claude"

    def __init__(
        self, client: object | None = None, model: str = DEFAULT_MODEL, effort: str = "low"
    ) -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self._client = client
        self.model = model
        self.effort = effort

    def judge(self, claim: Claim, passages: list[Passage]) -> list[PassageJudgement]:
        if not passages:
            return []
        body = "\n\n".join(f'<passage id="{p.id}">\n{p.text}\n</passage>' for p in passages)
        response = self._client.beta.messages.create(  # type: ignore[attr-defined]
            model=self.model,
            max_tokens=8000,
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            system=_SYSTEM,
            output_config={
                "effort": self.effort,
                "format": {"type": "json_schema", "schema": _SCHEMA},
            },
            messages=[{"role": "user", "content": f"<claim>{claim.text}</claim>\n\n{body}"}],
        )
        if response.stop_reason in ("refusal", "max_tokens"):
            log.warning("judge stopped with %s for claim %s", response.stop_reason, claim.id)
            return []
        text = "".join(b.text for b in response.content if getattr(b, "type", None) == "text")
        try:
            raw = json.loads(text)["judgements"]
        except (json.JSONDecodeError, KeyError, TypeError):
            log.warning("judge returned unparsable output for claim %s", claim.id)
            return []
        known = {p.id for p in passages}
        out = []
        for item in raw:
            try:
                j = PassageJudgement.model_validate(
                    {**item, "confidence": min(1.0, max(0.0, float(item.get("confidence", 0))))}
                )
            except (ValidationError, TypeError, ValueError):
                continue
            if j.passage_id in known:  # drop invented ids
                out.append(j)
        return out


def default_judge() -> EvidenceJudge:
    """Claude when credentials are configured, otherwise the offline heuristic."""
    choice = os.getenv("FACTCHECK_JUDGE", "auto").lower()
    if choice == "heuristic":
        return HeuristicJudge()
    if choice == "claude" or os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        try:
            return ClaudeJudge(model=os.getenv("FACTCHECK_MODEL", DEFAULT_MODEL))
        except Exception:  # SDK missing or misconfigured
            log.exception("falling back to heuristic judge")
    return HeuristicJudge()
