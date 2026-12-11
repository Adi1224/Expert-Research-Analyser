import io

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.pipeline import api
from app.pipeline.pipeline import ResearchPipeline
from app.pipeline.settings import PipelineSettings

from .fakes import FakeLLM


def test_upload_route_runs_pipeline(monkeypatch):
    monkeypatch.setattr(
        api,
        "build_pipeline",
        lambda http, settings: ResearchPipeline(
            FakeLLM(questions=["coral notes"]), None, None, PipelineSettings()
        ),
    )
    app = FastAPI()
    app.include_router(api.router)
    client = TestClient(app)
    resp = client.post(
        "/pipeline/research",
        data={"topic": "coral notes", "web_search": "false"},
        files={
            "files": ("notes.md", io.BytesIO(b"Coral notes: reefs are bleaching."), "text/markdown")
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["sources"][0]["kind"] == "text"
    assert body["claims"][0]["passage_ids"]

    bad = client.post(
        "/pipeline/research",
        data={"topic": "coral"},
        files={"files": ("x.exe", b"MZ", "application/octet-stream")},
    )
    assert bad.status_code == 415
