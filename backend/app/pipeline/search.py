"""Web search providers. Brave Search is the default; the protocol keeps it swappable."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

import httpx2 as httpx

BRAVE_WEB_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"


@dataclass
class SearchHit:
    title: str
    url: str
    snippet: str = ""
    extra_snippets: list[str] = field(default_factory=list)
    publisher: str | None = None
    page_age: str | None = None


class SearchProvider(Protocol):
    async def search(self, query: str, count: int) -> list[SearchHit]: ...


class SearchError(RuntimeError):
    pass


class BraveSearch:
    def __init__(self, api_key: str, client: httpx.AsyncClient, country: str | None = None) -> None:
        if not api_key:
            raise SearchError("BRAVE_SEARCH_API_KEY is not set")
        self.api_key = api_key
        self.client = client
        self.country = country

    async def search(self, query: str, count: int) -> list[SearchHit]:
        params: dict[str, str | int] = {
            "q": query,
            "count": max(1, min(count, 20)),
            "text_decorations": "false",
        }
        if self.country:
            params["country"] = self.country
        resp = await self.client.get(
            BRAVE_WEB_SEARCH_URL,
            params=params,
            headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
            timeout=20.0,
        )
        if resp.status_code == 429:
            raise SearchError("Brave Search rate limit or credit limit reached")
        if resp.status_code >= 400:
            raise SearchError(f"Brave Search returned HTTP {resp.status_code}")
        data = resp.json()
        hits: list[SearchHit] = []
        for r in (data.get("web") or {}).get("results") or []:
            url = r.get("url")
            if not url:
                continue
            profile = r.get("profile") or {}
            hits.append(
                SearchHit(
                    title=r.get("title") or url,
                    url=url,
                    snippet=r.get("description") or "",
                    extra_snippets=list(r.get("extra_snippets") or []),
                    publisher=profile.get("name"),
                    page_age=r.get("page_age"),
                )
            )
        return hits
