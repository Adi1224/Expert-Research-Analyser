import httpx2 as httpx

from app.core.config import get_settings
from app.pipeline import PipelineSettings, ResearchPipeline
from app.pipeline.models import (
    Claim,
    Passage,
    ResearchResult,
    Source,
    SourceKind,
    SubQuestion,
    SubQuestionFinding,
)
from app.schemas.research import ResearchDepth
from app.services.pipeline_analyser import PipelineAnalyser, to_report

from .fakes import FakeLLM


def _result() -> ResearchResult:
    sources = [
        Source(id="a", title="A", url="https://a.org/x", kind=SourceKind.web),
        Source(id="b", title="B", url="not a url", kind=SourceKind.pdf),
    ]
    passages = [
        Passage(id="a:p0", source_id="a", text="t", location="search snippet"),
        Passage(id="b:p0", source_id="b", text="t", location="p. 2"),
    ]
    claims = [
        Claim(id="c1", text="Finding one.", passage_ids=["a:p0"], sub_question_id="sq1"),
        Claim(id="c2", text="Summary claim.", passage_ids=["a:p0", "b:p0"]),
    ]
    return ResearchResult(
        topic="t",
        sub_questions=[SubQuestion(id="sq1", question="q")],
        sources=sources,
        passages=passages,
        claims=claims,
        findings=[SubQuestionFinding(sub_question_id="sq1", answer_markdown="x", claim_ids=["c1"])],
        summary_markdown="Summary claim. [1] [2]",
        summary_claim_ids=["c2"],
        warnings=["Search failed for 'q'"],
    )


def test_to_report_maps_claims_to_source_indices() -> None:
    report = to_report(_result())
    assert [f.statement for f in report.key_findings] == ["Summary claim."]
    assert report.key_findings[0].source_indices == [0, 1]
    assert report.key_findings[0].confidence == 0.75  # two independent sources
    assert str(report.sources[0].url) == "https://a.org/x"
    assert report.sources[1].url is None  # invalid URL dropped, not an error
    assert "Search failed" in report.summary


def test_snippet_only_claims_score_lower() -> None:
    result = _result()
    result.summary_claim_ids = []
    report = to_report(result)
    by_text = {f.statement: f.confidence for f in report.key_findings}
    assert by_text["Finding one."] < by_text["Summary claim."]


def test_pipeline_analyser_runs_synchronously_with_depth_settings() -> None:
    seen: list[PipelineSettings] = []
    upload_llm = FakeLLM(questions=["coral"])

    def factory(http: httpx.AsyncClient, settings: PipelineSettings) -> ResearchPipeline:
        seen.append(settings)
        return ResearchPipeline(upload_llm, None, None, settings)

    analyser = PipelineAnalyser(PipelineSettings(brave_api_key=None), pipeline_factory=factory)
    # No uploads and no search: the pipeline has nothing to analyse and says so.
    try:
        analyser.analyse("coral reefs", ResearchDepth.QUICK)
    except RuntimeError as exc:
        assert "nothing to analyse" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("expected RuntimeError")
    assert seen[0].max_sub_questions == 2


def test_settings_select_analyser(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from app.api import deps
    from app.services.analyser import StubAnalyser

    monkeypatch.setenv("ERA_ANALYSER", "pipeline")
    get_settings.cache_clear()
    deps.get_research_service.cache_clear()
    try:
        assert isinstance(deps.get_research_service()._analyser, PipelineAnalyser)
    finally:
        monkeypatch.delenv("ERA_ANALYSER")
        get_settings.cache_clear()
        deps.get_research_service.cache_clear()
    assert isinstance(deps.get_research_service()._analyser, StubAnalyser)
