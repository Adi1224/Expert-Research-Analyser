"""FastAPI dependencies. Override these in tests via ``app.dependency_overrides``."""

from functools import lru_cache

from app.services.analyser import StubAnalyser
from app.services.research import ResearchService


@lru_cache
def get_research_service() -> ResearchService:
    return ResearchService(analyser=StubAnalyser())
