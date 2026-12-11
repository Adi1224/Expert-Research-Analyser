"""Assemble a Report: verify claims (if needed), draft prose, number citations."""

from __future__ import annotations

from datetime import UTC, datetime

from app.factcheck.judges import EvidenceJudge, default_judge
from app.factcheck.models import Verdict
from app.factcheck.verifier import ClaimVerifier, VerifierConfig, summarize

from .citations import CitationRegistry
from .models import Finding, Report, ReportRequest, ReportSection
from .writers import ReportWriter, default_writer

_VERDICT_ORDER = {Verdict.supported: 0, Verdict.disputed: 1, Verdict.unverified: 2}


def build_report(
    req: ReportRequest,
    writer: ReportWriter | None = None,
    judge: EvidenceJudge | None = None,
    config: VerifierConfig | None = None,
) -> Report:
    writer = writer or default_writer()
    if req.verifications is not None:
        verifications, method = req.verifications, "provided"
    else:
        judge = judge or default_judge()
        verifications = ClaimVerifier(req.corpus, judge=judge, config=config).verify_all()
        method = judge.name

    draft = writer.write(
        req.topic, req.corpus, verifications, req.sub_questions, req.summary_markdown
    )
    reg = CitationRegistry(req.corpus.sources)

    # Resolve in reading order so [1] is the first source the reader meets.
    summary = reg.resolve(draft.executive_summary)
    insights = [reg.resolve(i) for i in draft.key_insights]
    sections = [ReportSection(heading=s.heading, body=reg.resolve(s.body)) for s in draft.sections]

    claims = {c.id: c for c in req.corpus.claims}
    questions = {q.id: q.question for q in req.sub_questions}
    findings = []
    for v in sorted(verifications, key=lambda v: (_VERDICT_ORDER[v.verdict], -v.confidence)):
        qid = claims[v.claim_id].sub_question_id if v.claim_id in claims else None
        findings.append(
            Finding(
                claim_id=v.claim_id,
                text=v.claim_text,
                verdict=v.verdict,
                confidence=v.confidence,
                rationale=v.rationale,
                supporting_citations=reg.numbers(v.supporting_source_ids),
                contradicting_citations=reg.numbers(v.contradicting_source_ids),
                section=questions.get(qid) if qid else None,
            )
        )

    stats = summarize(verifications, method)
    methodology = (
        f"{len(req.corpus.sources)} sources and {len(req.corpus.passages)} passages were analysed. "
        f"Each of {stats.total} key claims was checked against passages from other sources "
        f"(judge: {method}). Sources from the same domain or publisher count as one. A claim is "
        "supported when at least two independent sources back it and none credibly contradicts it, "
        "disputed when any independent source contradicts it, and unverified otherwise."
    )
    return Report(
        title=req.title or draft.title,
        topic=req.topic,
        generated_at=datetime.now(UTC),
        executive_summary=summary,
        key_insights=insights,
        sections=sections,
        findings=findings,
        stats=stats,
        methodology=methodology,
        references=reg.references(),
        writer=writer.name,
    )
