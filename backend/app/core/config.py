"""Application settings, loaded from environment variables (prefix ``ERA_``) or a .env file."""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ERA_", env_file=".env", extra="ignore")

    app_name: str = "Expert Research Analyser"
    version: str = "0.1.0"
    environment: str = "development"
    api_prefix: str = "/api"
    cors_origins: list[str] = ["http://localhost:3000"]
    # "pipeline" runs the real research pipeline (needs Anthropic credentials, and
    # BRAVE_SEARCH_API_KEY for web search); "stub" returns placeholder reports.
    analyser: Literal["stub", "pipeline"] = "stub"


@lru_cache
def get_settings() -> Settings:
    return Settings()
