import httpx
from dataclasses import dataclass

from app.core.config import settings


@dataclass
class SearchHit:
    url: str
    title: str
    snippet: str
    position: int


class TavilySearchAdapter:
    async def search(self, query: str, limit: int) -> list[SearchHit]:

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://api.tavily.com/search",
                json={
                    "api_key": settings.tavily_api_key,
                    "query": query,
                    "search_depth": "advanced",
                    "max_results": limit,
                },
            )

        response.raise_for_status()
        data = response.json()

        hits: list[SearchHit] = []

        for i, item in enumerate(data.get("results", []), start=1):
            hits.append(
                SearchHit(
                    url=item["url"],
                    title=item.get("title", ""),
                    snippet=item.get("content", "")[:500],
                    position=i,
                )
            )

        return hits
