import re

import pytest

from app.pipeline.models import Document, Source, SourceKind
from app.pipeline.pipeline import ResearchInputs, ResearchPipeline
from app.pipeline.search import SearchHit
from app.pipeline.settings import PipelineSettings

from .fakes import FakeFetcher, FakeLLM, FakeSearch

PAGE = "<html><head><title>{t}</title></head><body><article><p>{body}</p></article></body></html>"

pytestmark = pytest.mark.anyio


def _upload() -> Document:
    return Document(
        source=Source(id="src_up", title="My notes.pdf", kind=SourceKind.pdf),
        sections=[
            (
                "p. 1",
                "Coral reefs host a quarter of marine species. "
                "Coral bleaching is rising with ocean warming.",
            )
        ],
    )


def _pipeline(
    llm: FakeLLM, search: FakeSearch | None = None, fetcher: FakeFetcher | None = None
) -> ResearchPipeline:
    return ResearchPipeline(
        llm=llm, search=search, fetcher=fetcher, settings=PipelineSettings(brave_api_key=None)
    )


async def test_end_to_end_claims_link_to_cited_passages():
    hits = [
        SearchHit(title="Reef study", url="https://a.org/reef", snippet="s"),
        SearchHit(
            title="Dead link",
            url="https://b.org/gone",
            snippet="Coral reefs bleaching snippet text",
            publisher="B",
        ),
    ]
    fetcher = FakeFetcher(
        {
            "https://a.org/reef": PAGE.format(
                t="Reef study", body="Coral reefs face bleaching from warming oceans worldwide."
            )
        }
    )
    llm = FakeLLM(questions=["What threatens coral reefs?", "How fast is coral bleaching rising?"])
    result = await _pipeline(llm, FakeSearch(hits), fetcher).run(
        ResearchInputs(topic="coral reefs", documents=[_upload()])
    )

    assert [sq.id for sq in result.sub_questions] == ["sq1", "sq2"]
    assert {s.id for s in result.sources} >= {"src_up"}
    kinds = {s.kind for s in result.sources}
    assert SourceKind.web in kinds and SourceKind.pdf in kinds
    # failed fetch fell back to search snippets
    snippet_passages = [p for p in result.passages if p.location == "search snippet"]
    assert snippet_passages

    passage_ids = {p.id for p in result.passages}
    assert result.claims
    for claim in result.claims:
        assert claim.passage_ids and set(claim.passage_ids) <= passage_ids
        # FakeLLM cites block 0 of each document: the claim names that passage's source
        src = next(s for s in result.sources if s.id == claim.passage_ids[0].split(":p")[0])
        assert src.title in claim.text

    # claims are split between findings and summary, ids unique
    ids = [c.id for c in result.claims]
    assert len(ids) == len(set(ids))
    finding_ids = {cid for f in result.findings for cid in f.claim_ids}
    assert finding_ids | set(result.summary_claim_ids) == set(ids)
    assert all(c.sub_question_id for c in result.claims if c.id in finding_ids)

    # markers are numbered by source order and placed after the claim text
    assert "\x00" not in result.summary_markdown
    markers = {
        int(n)
        for n in re.findall(
            r"\[(\d+)\]",
            result.summary_markdown + "".join(f.answer_markdown for f in result.findings),
        )
    }
    assert markers and markers <= set(range(1, len(result.sources) + 1))
    assert re.search(r"\.\s\[\d+\]", result.findings[0].answer_markdown)


async def test_no_search_configured_uses_uploads_and_warns():
    llm = FakeLLM()
    result = await _pipeline(llm).run(
        ResearchInputs(topic="coral reefs bleaching", documents=[_upload()])
    )
    assert any("BRAVE_SEARCH_API_KEY" in w for w in result.warnings)
    assert [s.id for s in result.sources] == ["src_up"]


async def test_failures_are_isolated():
    llm = FakeLLM(
        questions=["Coral bleaching causes", "Coral reefs broken question"], fail_on="broken"
    )
    result = await _pipeline(llm, FakeSearch([], fail=True), FakeFetcher({})).run(
        ResearchInputs(
            topic="coral reefs", documents=[_upload()], urls=["https://nowhere.example/x"]
        )
    )
    assert any("Search failed" in w for w in result.warnings)
    assert any("Could not load https://nowhere.example/x" in w for w in result.warnings)
    assert any("broken" in w for w in result.warnings)
    assert result.findings[0].claim_ids and result.findings[1].claim_ids == []


async def test_nothing_to_analyse_raises():
    with pytest.raises(RuntimeError, match="nothing to analyse"):
        await _pipeline(FakeLLM()).run(ResearchInputs(topic="anything"))
