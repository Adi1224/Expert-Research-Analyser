import httpx2 as httpx
import pytest

from app.pipeline.search import BraveSearch, SearchError

pytestmark = pytest.mark.anyio


async def test_brave_parses_results_and_sends_key():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["token"] = request.headers["x-subscription-token"]
        seen["q"] = request.url.params["q"]
        return httpx.Response(
            200,
            json={
                "web": {
                    "results": [
                        {
                            "title": "A",
                            "url": "https://a.org",
                            "description": "desc",
                            "extra_snippets": ["more"],
                            "profile": {"name": "A Org"},
                        },
                        {"title": "no url"},
                    ]
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        hits = await BraveSearch("k", client).search("coral reefs", 5)
    assert seen == {"token": "k", "q": "coral reefs"}
    assert len(hits) == 1 and hits[0].publisher == "A Org" and hits[0].extra_snippets == ["more"]


async def test_brave_errors_are_reported():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(429))
    ) as client:
        with pytest.raises(SearchError, match="rate limit"):
            await BraveSearch("k", client).search("q", 5)
