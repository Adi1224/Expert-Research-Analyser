"""The research pipeline.

topic -> plan sub-questions -> web search + ingest uploads/URLs -> chunk + index
-> per sub-question retrieval -> Claude answers with native citations
-> claims linked to passage ids -> cited executive summary.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from .chunking import chunk_document
from .ids import short_hash
from .index import BM25Index, Retriever
from .ingest.web import Fetcher
from .llm import LLM, AnswerSegment, SourceBundle
from .models import (
    Claim,
    Document,
    Passage,
    ResearchResult,
    Source,
    SourceKind,
    SubQuestion,
    SubQuestionFinding,
)
from .search import SearchHit, SearchProvider
from .settings import PipelineSettings

log = logging.getLogger(__name__)

ProgressFn = Callable[[str, str], None]


@dataclass
class ResearchInputs:
    topic: str
    documents: list[Document] = field(default_factory=list)  # already-loaded uploads
    urls: list[str] = field(default_factory=list)
    web_search: bool = True


class ResearchPipeline:
    def __init__(
        self,
        llm: LLM,
        search: SearchProvider | None,
        fetcher: Fetcher | None,
        settings: PipelineSettings | None = None,
        retriever_factory: Callable[[], Retriever] = BM25Index,
    ) -> None:
        self.llm = llm
        self.search = search
        self.fetcher = fetcher
        self.settings = settings or PipelineSettings()
        self.retriever_factory = retriever_factory

    async def run(
        self, inputs: ResearchInputs, on_progress: ProgressFn | None = None
    ) -> ResearchResult:
        progress = on_progress or (lambda stage, detail: None)
        s = self.settings
        warnings: list[str] = []
        topic = inputs.topic.strip()

        # 1. Plan
        progress("planning", topic)
        planned = await self.llm.plan(topic, s.max_sub_questions)
        sub_questions = [
            SubQuestion(
                id=f"sq{i}",
                question=p.question,
                rationale=p.rationale,
                search_queries=p.search_queries,
            )
            for i, p in enumerate(planned, start=1)
        ]
        if not sub_questions:
            sub_questions = [SubQuestion(id="sq1", question=topic, search_queries=[topic])]

        # 2. Gather
        documents: list[Document] = list(inputs.documents)
        progress(
            "gathering",
            f"{len(inputs.urls)} URLs, web search {'on' if inputs.web_search else 'off'}",
        )
        documents += await self._fetch_urls(inputs.urls, SourceKind.url, warnings)
        if inputs.web_search:
            documents += await self._web_documents(sub_questions, warnings)
        documents = _dedupe_documents(documents)

        # 3. Chunk + index
        index = self.retriever_factory()
        all_passages: dict[str, Passage] = {}
        sources: dict[str, Source] = {}
        for doc in documents:
            passages = chunk_document(doc, s.chunk_chars, s.chunk_overlap_chars)
            if not passages:
                warnings.append(f"No readable text in {doc.source.title}")
                continue
            sources[doc.source.id] = doc.source
            for p in passages:
                all_passages[p.id] = p
            index.add(passages)
        progress("indexed", f"{len(sources)} sources, {len(all_passages)} passages")
        if not all_passages:
            raise RuntimeError(
                "No source material was found or uploaded, so there is nothing to analyse"
            )

        # 4. Answer each sub-question from its retrieved passages
        sem = asyncio.Semaphore(s.concurrency)
        used_passages: dict[str, Passage] = {}
        claims: list[Claim] = []

        async def answer(
            sq: SubQuestion,
        ) -> tuple[SubQuestion, list[SourceBundle], list[AnswerSegment]]:
            query = " ".join([sq.question, *sq.search_queries])
            hits = [p for p, _ in index.search(query, s.passages_per_question)]
            bundles = _bundle(hits, sources)
            async with sem:
                progress("analysing", sq.question)
                segments = await self.llm.answer(sq.question, bundles) if bundles else []
            return sq, bundles, segments

        answered = await asyncio.gather(
            *(answer(sq) for sq in sub_questions), return_exceptions=True
        )
        findings: list[SubQuestionFinding] = []
        for sq, outcome in zip(sub_questions, answered, strict=True):
            if isinstance(outcome, BaseException):
                log.warning("sub-question %s failed: %s", sq.id, outcome)
                warnings.append(f"Could not answer '{sq.question}': {outcome}")
                findings.append(
                    SubQuestionFinding(sub_question_id=sq.id, answer_markdown="", claim_ids=[])
                )
                continue
            _, bundles, segments = outcome
            if not bundles:
                warnings.append(f"No relevant passages found for '{sq.question}'")
            for b in bundles:
                for p in b.passages:
                    used_passages[p.id] = p
            new_claims, ordered = _claims_from_segments(
                segments, bundles, sq.id, start=len(claims) + 1
            )
            claims += new_claims
            findings.append(
                SubQuestionFinding(
                    sub_question_id=sq.id,
                    answer_markdown=_render_placeholder(ordered),
                    claim_ids=[c.id for c in new_claims],
                )
            )

        # 5. Executive summary over the passages that backed the findings
        cited_ids = list(dict.fromkeys(pid for c in claims for pid in c.passage_ids))
        summary_passages = [all_passages[pid] for pid in cited_ids][:40]
        if not summary_passages:
            summary_passages = [p for p, _ in index.search(topic, s.passages_per_question)]
        progress("summarising", topic)
        summary_claims: list[Claim] = []
        summary_md = ""
        try:
            bundles = _bundle(summary_passages, sources)
            segments = await self.llm.summarise(topic, bundles)
            for b in bundles:
                for p in b.passages:
                    used_passages[p.id] = p
            summary_claims, ordered = _claims_from_segments(
                segments, bundles, None, start=len(claims) + 1
            )
            claims += summary_claims
            summary_md = _render_placeholder(ordered)
        except Exception as exc:
            log.warning("summary failed: %s", exc)
            warnings.append(f"Executive summary failed: {exc}")

        # 6. Assemble: number sources in first-cited order for readable markers.
        used_source_ids = list(dict.fromkeys(p.source_id for p in used_passages.values()))
        cited_order = list(
            dict.fromkeys(all_passages[pid].source_id for c in claims for pid in c.passage_ids)
        )
        ordered_sources = cited_order + [sid for sid in used_source_ids if sid not in cited_order]
        numbers = {sid: i for i, sid in enumerate(ordered_sources, start=1)}
        claim_map = {c.id: c for c in claims}

        def render(md: str) -> str:
            return _render_markers(md, claim_map, all_passages, numbers)

        for f in findings:
            f.answer_markdown = render(f.answer_markdown)
        progress("done", f"{len(claims)} claims")
        return ResearchResult(
            topic=topic,
            sub_questions=sub_questions,
            sources=[sources[sid] for sid in ordered_sources],
            passages=sorted(used_passages.values(), key=lambda p: (numbers[p.source_id], p.id)),
            claims=claims,
            findings=findings,
            summary_markdown=render(summary_md),
            summary_claim_ids=[c.id for c in summary_claims],
            warnings=warnings,
        )

    # ------------------------------------------------------------ gathering

    async def _web_documents(
        self, sub_questions: Sequence[SubQuestion], warnings: list[str]
    ) -> list[Document]:
        if self.search is None:
            warnings.append(
                "Web search is not configured (set BRAVE_SEARCH_API_KEY); "
                "used uploads and URLs only"
            )
            return []
        s = self.settings
        queries = list(
            dict.fromkeys(q for sq in sub_questions for q in (sq.search_queries or [sq.question]))
        )
        results = await asyncio.gather(
            *(self.search.search(q, s.results_per_query) for q in queries), return_exceptions=True
        )
        hits: dict[str, SearchHit] = {}
        # Round-robin across queries so every sub-question gets coverage under the page cap.
        lists: list[list[SearchHit]] = []
        for q, r in zip(queries, results, strict=True):
            if isinstance(r, BaseException):
                warnings.append(f"Search failed for '{q}': {r}")
                lists.append([])
            else:
                lists.append(r)
        for rank in range(max((len(x) for x in lists), default=0)):
            for lst in lists:
                if rank < len(lst) and len(hits) < s.max_web_pages:
                    hits.setdefault(_norm_url(lst[rank].url), lst[rank])
        docs = await self._fetch_hits(list(hits.values()), warnings)
        return docs

    async def _fetch_hits(self, hits: list[SearchHit], warnings: list[str]) -> list[Document]:
        sem = asyncio.Semaphore(max(self.settings.concurrency * 2, 4))

        async def one(hit: SearchHit) -> Document | None:
            async with sem:
                try:
                    if self.fetcher is None:
                        raise RuntimeError("page fetching disabled")
                    doc = await self.fetcher.fetch(hit.url, SourceKind.web, title=hit.title)
                    if hit.publisher and not doc.source.publisher:
                        doc.source.publisher = hit.publisher
                    if doc.sections:
                        return doc
                except Exception as exc:
                    log.info("fetch failed for %s: %s", hit.url, exc)
                # Fall back to the search snippets so the result is still citable.
                text = "\n\n".join(t for t in [hit.snippet, *hit.extra_snippets] if t)
                if not text:
                    return None
                return Document(
                    source=Source(
                        id=f"src_{short_hash(hit.url)}",
                        title=hit.title,
                        url=hit.url,
                        publisher=hit.publisher,
                        kind=SourceKind.web,
                    ),
                    sections=[("search snippet", text)],
                )

        docs = await asyncio.gather(*(one(h) for h in hits))
        return [d for d in docs if d is not None]

    async def _fetch_urls(
        self, urls: list[str], kind: SourceKind, warnings: list[str]
    ) -> list[Document]:
        if not urls:
            return []
        if self.fetcher is None:
            warnings.append("URL fetching is not configured")
            return []
        fetcher = self.fetcher
        results = await asyncio.gather(
            *(fetcher.fetch(u, kind) for u in urls), return_exceptions=True
        )
        docs: list[Document] = []
        for u, r in zip(urls, results, strict=True):
            if isinstance(r, BaseException):
                warnings.append(f"Could not load {u}: {r}")
            else:
                docs.append(r)
        return docs


# ---------------------------------------------------------------- helpers


def _norm_url(url: str) -> str:
    return url.split("#", 1)[0].rstrip("/")


def _dedupe_documents(docs: list[Document]) -> list[Document]:
    seen: set[str] = set()
    out: list[Document] = []
    for d in docs:
        key = _norm_url(d.source.url) if d.source.url else d.source.id
        if key in seen or d.source.id in seen:
            continue
        seen.update({key, d.source.id})
        out.append(d)
    return out


def _bundle(passages: list[Passage], sources: dict[str, Source]) -> list[SourceBundle]:
    """Group passages by source (first-seen order), passages in document order."""
    by_source: dict[str, list[Passage]] = {}
    for p in passages:
        by_source.setdefault(p.source_id, []).append(p)
    bundles = []
    for sid, ps in by_source.items():
        ps.sort(key=lambda p: int(p.id.rsplit(":p", 1)[1]))
        bundles.append(SourceBundle(source=sources[sid], passages=ps))
    return bundles


_MARK = "\x00claim:{}\x00"


def _claims_from_segments(
    segments: list[AnswerSegment],
    bundles: list[SourceBundle],
    sub_question_id: str | None,
    start: int,
) -> tuple[list[Claim], list[tuple[str, str | None]]]:
    """Cited segments become claims. Returns claims and (text, claim_id|None) in order."""
    claims: list[Claim] = []
    ordered: list[tuple[str, str | None]] = []
    n = start
    for seg in segments:
        passage_ids: list[str] = []
        quotes: list[str] = []
        for c in seg.citations:
            if not 0 <= c.document_index < len(bundles):
                continue
            passages = bundles[c.document_index].passages
            end = max(c.end_block_index, c.start_block_index + 1)
            for i in range(c.start_block_index, min(end, len(passages))):
                passage_ids.append(passages[i].id)
            if c.cited_text:
                quotes.append(c.cited_text.strip())
        passage_ids = list(dict.fromkeys(passage_ids))
        text = seg.text.strip()
        if passage_ids and text:
            claim = Claim(
                id=f"c{n}",
                text=text,
                passage_ids=passage_ids,
                sub_question_id=sub_question_id,
                cited_text=list(dict.fromkeys(quotes)),
            )
            n += 1
            claims.append(claim)
            ordered.append((seg.text, claim.id))
        else:
            ordered.append((seg.text, None))
    return claims, ordered


def _render_placeholder(ordered: list[tuple[str, str | None]]) -> str:
    """Join segments, leaving a marker after each claim to fill once sources are numbered."""
    out = []
    for text, claim_id in ordered:
        if claim_id is None:
            out.append(text)
        else:
            stripped = text.rstrip()
            out.append(stripped + _MARK.format(claim_id) + text[len(stripped) :])
    return "".join(out).strip()


def _render_markers(
    md: str, claims: dict[str, Claim], passages: dict[str, Passage], numbers: dict[str, int]
) -> str:
    for cid, claim in claims.items():
        mark = _MARK.format(cid)
        if mark not in md:
            continue
        nums = sorted({numbers[passages[pid].source_id] for pid in claim.passage_ids})
        md = md.replace(mark, "".join(f" [{n}]" for n in nums))
    return md
