from __future__ import annotations

from app.pipeline.ingest.web import html_to_document
from app.pipeline.llm import AnswerSegment, CitationSpan, PlannedSubQuestion, SourceBundle
from app.pipeline.models import Document, SourceKind
from app.pipeline.search import SearchHit


class FakeLLM:
    """Cites the first passage of each document it is given, one claim per document."""

    def __init__(self, questions: list[str] | None = None, fail_on: str | None = None) -> None:
        self.questions = questions or ["What is X?", "Why does X matter?"]
        self.fail_on = fail_on
        self.answer_calls: list[tuple[str, list[SourceBundle]]] = []
        self.summary_calls: list[list[SourceBundle]] = []

    async def plan(self, topic: str, max_questions: int) -> list[PlannedSubQuestion]:
        return [
            PlannedSubQuestion(question=q, rationale="r", search_queries=[f"{topic} {q}"])
            for q in self.questions[:max_questions]
        ]

    def _segments(self, bundles: list[SourceBundle]) -> list[AnswerSegment]:
        segs = [AnswerSegment(text="Overview:\n\n")]
        for i, b in enumerate(bundles):
            segs.append(
                AnswerSegment(
                    text=f"Claim from {b.source.title}.",
                    citations=[CitationSpan(i, 0, 1, b.passages[0].text[:30])],
                )
            )
            segs.append(AnswerSegment(text="\n"))
        return segs

    async def answer(self, question: str, bundles: list[SourceBundle]) -> list[AnswerSegment]:
        if self.fail_on and self.fail_on in question:
            raise RuntimeError("boom")
        self.answer_calls.append((question, bundles))
        return self._segments(bundles)

    async def summarise(self, topic: str, bundles: list[SourceBundle]) -> list[AnswerSegment]:
        self.summary_calls.append(bundles)
        return self._segments(bundles)


class FakeSearch:
    def __init__(self, hits: list[SearchHit], fail: bool = False) -> None:
        self.hits = hits
        self.fail = fail
        self.queries: list[str] = []

    async def search(self, query: str, count: int) -> list[SearchHit]:
        self.queries.append(query)
        if self.fail:
            raise RuntimeError("search down")
        return self.hits[:count]


class FakeFetcher:
    def __init__(self, pages: dict[str, str]) -> None:
        self.pages = pages
        self.fetched: list[str] = []

    async def fetch(
        self, url: str, kind: SourceKind = SourceKind.url, title: str | None = None
    ) -> Document:
        self.fetched.append(url)
        if url not in self.pages:
            raise ValueError("404")
        return html_to_document(self.pages[url], url, kind, fallback_title=title)
