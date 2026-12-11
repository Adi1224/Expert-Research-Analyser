from uuid import uuid4

import pytest

from app.schemas.research import ResearchDepth, ResearchReport, ResearchRequest, ResearchStatus
from app.services.analyser import StubAnalyser
from app.services.research import ResearchService


def test_create_research_returns_completed_job(client):
    response = client.post("/api/research", json={"topic": "  Solid-state batteries  "})
    assert response.status_code == 201
    body = response.json()
    assert body["topic"] == "Solid-state batteries"
    assert body["status"] == "completed"
    assert body["depth"] == "standard"
    assert len(body["report"]["key_findings"]) == 3


@pytest.mark.parametrize("topic", ["", "ab", "x" * 501])
def test_create_research_rejects_invalid_topic(client, topic):
    response = client.post("/api/research", json={"topic": topic})
    assert response.status_code == 422


def test_get_and_list_research(client):
    created = client.post("/api/research", json={"topic": "CRISPR", "depth": "deep"}).json()

    fetched = client.get(f"/api/research/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == created

    listed = client.get("/api/research").json()
    assert [job["id"] for job in listed] == [created["id"]]


def test_get_unknown_research_returns_404(client):
    response = client.get(f"/api/research/{uuid4()}")
    assert response.status_code == 404


def test_stub_findings_scale_with_depth():
    analyser = StubAnalyser()
    counts = {d: len(analyser.analyse("topic", d).key_findings) for d in ResearchDepth}
    assert counts[ResearchDepth.QUICK] < counts[ResearchDepth.STANDARD] < counts[ResearchDepth.DEEP]


def test_analyser_failure_marks_job_failed():
    class BrokenAnalyser:
        def analyse(self, topic: str, depth: ResearchDepth) -> ResearchReport:
            raise RuntimeError("upstream unavailable")

    job = ResearchService(analyser=BrokenAnalyser()).create(ResearchRequest(topic="anything"))
    assert job.status is ResearchStatus.FAILED
    assert job.error == "upstream unavailable"
    assert job.report is None
