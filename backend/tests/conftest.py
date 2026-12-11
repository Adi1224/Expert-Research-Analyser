from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.api.deps import get_research_service
from app.main import create_app
from app.services.analyser import StubAnalyser
from app.services.research import ResearchService


@pytest.fixture
def client() -> Iterator[TestClient]:
    """A test client with a fresh, isolated research service per test."""
    app = create_app()
    service = ResearchService(analyser=StubAnalyser())
    app.dependency_overrides[get_research_service] = lambda: service
    with TestClient(app) as test_client:
        yield test_client
