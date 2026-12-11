"""FastAPI dependencies. Override these in tests via ``app.dependency_overrides``."""

from functools import lru_cache

from app.core.config import get_settings
from app.services.analyser import Analyser, StubAnalyser
from app.services.pipeline_analyser import PipelineAnalyser
from app.services.research import ResearchService


@lru_cache
def get_research_service() -> ResearchService:
    analyser: Analyser = (
        PipelineAnalyser() if get_settings().analyser == "pipeline" else StubAnalyser()
    )
    return ResearchService(analyser=analyser)
