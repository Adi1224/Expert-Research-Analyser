from __future__ import annotations

import json
import re
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.factcheck.judges import HeuristicJudge
from app.factcheck.models import Source, Verdict
from app.reports.builder import build_report
from app.reports.citations import CitationRegistry, format_reference
from app.reports.models import ReportRequest
from app.reports.render import to_html, to_markdown
from app.reports.router import _SAMPLE
from app.reports.router import router as reports_router
from app.reports.writers import ClaudeWriter, Draft, DraftSection, TemplateWriter


def _client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("FACTCHECK_JUDGE", "heuristic")
    monkeypatch.setenv("REPORT_WRITER", "template")
    app = FastAPI()
    app.include_router(reports_router, prefix="/api")
    return TestClient(app)


def _sample() -> ReportRequest:
    return ReportRequest.model_validate_json(_SAMPLE.read_text())


def test_citations_numbered_by_first_appearance_and_unknown_dropped():
    reg = CitationRegistry([Source(id="x", title="X"), Source(id="y", title="Y")])
    assert reg.resolve("First [[S:y]]. Then [[S:x, y, ghost]].") == "First[1]. Then[1][2]."
    assert [r.source_id for r in reg.references()] == ["y", "x"]


def test_format_reference():
    s = Source(
        id="s",
        title="T",
        url="https://e.example",
        author="Doe, J.",
        publisher="Pub",
        published_at="2024-02-01",
    )
    assert format_reference(s) == "Doe, J. (2024). T. Pub. https://e.example"
    assert format_reference(Source(id="s", title="T")) == "(n.d.). T."


def test_sample_report_verdicts_and_citations():
    report = build_report(_sample(), writer=TemplateWriter(), judge=HeuristicJudge())
    verdicts = {f.claim_id: f.verdict for f in report.findings}
    assert verdicts == {
        "c1": Verdict.supported,  # three independent outlets
        "c2": Verdict.disputed,  # survey says not lower in poorly insulated homes
        "c3": Verdict.unverified,  # only the trial says so
        "c4": Verdict.unverified,  # second copy is the same outlet
    }
    # Every [n] used in the text points at a reference, and references are 1..N.
    numbers = [r.number for r in report.references]
    assert numbers == list(range(1, len(numbers) + 1))
    text = " ".join(
        [report.executive_summary, *report.key_insights, *(s.body for s in report.sections)]
    )
    assert {int(n) for n in re.findall(r"\[(\d+)\]", text)} <= set(numbers)
    for f in report.findings:
        assert set(f.supporting_citations + f.contradicting_citations) <= set(numbers)
    assert (
        report.stats.supported == 1 and report.stats.disputed == 1 and report.stats.unverified == 2
    )


class _InventingWriter:
    name = "inventing"

    def write(self, *args, **kwargs):
        return Draft(
            title="T",
            executive_summary="Claim [[S:s2]] and fake [[S:made-up]].",
            sections=[DraftSection(heading="H", body="More [[S:s1]].")],
        )


def test_writer_cannot_invent_references():
    report = build_report(_sample(), writer=_InventingWriter(), judge=HeuristicJudge())
    assert report.executive_summary == "Claim[1] and fake."
    assert report.references[0].source_id == "s2"
    assert "made-up" not in {r.source_id for r in report.references}


def test_provided_verifications_skip_the_judge():
    req = _sample()
    first = build_report(req, writer=TemplateWriter(), judge=HeuristicJudge())

    class Boom:
        name = "boom"

        def judge(self, *a):
            raise AssertionError("should not be called")

    from app.factcheck.verifier import ClaimVerifier

    req.verifications = ClaimVerifier(req.corpus, judge=HeuristicJudge()).verify_all()
    second = build_report(req, writer=TemplateWriter(), judge=Boom())
    assert second.stats.method == "provided"
    assert [f.verdict for f in second.findings] == [f.verdict for f in first.findings]


def test_html_export_escapes_and_links():
    req = _sample()
    req.corpus.sources[0].title = "<script>alert(1)</script>"
    report = build_report(req, writer=TemplateWriter(), judge=HeuristicJudge())
    html = to_html(report)
    assert "<script>alert" not in html
    assert 'href="#ref-1"' in html and "id='ref-1'" in html
    md = to_markdown(report)
    assert md.startswith("# Sample report") and "## References" in md


def test_sample_and_export_endpoints(monkeypatch):
    client = _client(monkeypatch)
    sample = client.get("/api/reports/sample")
    assert sample.status_code == 200
    report = sample.json()
    for fmt, mime, ext in [
        ("markdown", "text/markdown", "md"),
        ("html", "text/html", "html"),
        ("json", "application/json", "json"),
    ]:
        res = client.post(f"/api/reports/export?format={fmt}", json=report)
        assert res.status_code == 200, res.text
        assert res.headers["content-type"].startswith(mime)
        assert res.headers["content-disposition"].endswith(f'.{ext}"')
    assert (
        json.loads(client.post("/api/reports/export?format=json", json=report).text)["title"]
        == report["title"]
    )


def test_create_report_endpoint(monkeypatch):
    client = _client(monkeypatch)
    res = client.post("/api/reports", json=json.loads(_SAMPLE.read_text()))
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["writer"] == "template" and body["stats"]["method"] == "heuristic"
    assert body["references"]


class _FakeStream:
    def __init__(self, text: str, stop: str) -> None:
        block = type("B", (), {"type": "text", "text": text})()
        self._msg = type("M", (), {"content": [block], "stop_reason": stop})()

    def __enter__(self) -> _FakeStream:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_final_message(self) -> object:
        return self._msg


def _fake_writer_client(text: str, stop: str = "end_turn") -> Any:
    calls: list[dict[str, Any]] = []

    class Messages:
        def stream(self, **kw: Any) -> _FakeStream:
            calls.append(kw)
            return _FakeStream(text, stop)

    client = type("C", (), {"beta": type("Beta", (), {"messages": Messages()})(), "calls": calls})()
    return client


def test_claude_writer_output_is_used_and_cited():
    draft = {
        "title": "Heat pumps",
        "executive_summary": "Sales grew [[S:s3]].",
        "key_insights": ["Growth is broad [[S:s1,s2]]."],
        "sections": [{"heading": "Growth", "body": "Up 18% [[S:s1]]."}],
    }
    client = _fake_writer_client(json.dumps(draft))
    report = build_report(_sample(), writer=ClaudeWriter(client=client), judge=HeuristicJudge())
    assert report.writer == "claude"
    assert report.executive_summary == "Sales grew[1]."
    assert report.key_insights == ["Growth is broad[2][3]."]
    assert client.calls[0]["model"] == "claude-opus-5-5"
    assert "<research>" in client.calls[0]["messages"][0]["content"]


@pytest.mark.parametrize(("text", "stop"), [("{}", "end_turn"), ("ok", "refusal")])
def test_claude_writer_falls_back_to_template(text: str, stop: str) -> None:
    writer = ClaudeWriter(client=_fake_writer_client(text, stop))
    report = build_report(_sample(), writer=writer, judge=HeuristicJudge())
    assert report.executive_summary.startswith(
        'This report examines "Residential heat pump adoption"'
    )
