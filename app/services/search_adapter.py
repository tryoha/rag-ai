import logging
from dataclasses import dataclass

import httpx

from app.core.config import settings
from app.services.url_utils import normalize_url, should_skip_url
from app.services.tavily_search import TavilySearchAdapter


logger = logging.getLogger(__name__)


def get_search_adapter():

    if settings.search_provider == "tavily":
        return TavilySearchAdapter()

    return MockYandexSearchAdapter()


class YandexSearchError(Exception):
    pass


@dataclass
class SearchHit:
    url: str
    title: str | None
    snippet: str | None
    position: int


class YandexSearchAdapter:
    async def search(self, query: str, limit: int) -> list[SearchHit]:
        raise NotImplementedError


class MockYandexSearchAdapter(YandexSearchAdapter):
    async def search(self, query: str, limit: int) -> list[SearchHit]:
        demo = [
            SearchHit(
                url="https://www.postgresql.org/",
                title="PostgreSQL",
                snippet="The official PostgreSQL website.",
                position=1,
            ),
            SearchHit(
                url="https://github.com/pgvector/pgvector",
                title="pgvector",
                snippet="Open-source vector similarity search for Postgres.",
                position=2,
            ),
            SearchHit(
                url="https://github.com/ollama/ollama",
                title="Ollama",
                snippet="Run large language models locally.",
                position=3,
            ),
        ]
        return demo[:limit]


class YandexXmlSearchAdapter(YandexSearchAdapter):
    async def search(self, query: str, limit: int) -> list[SearchHit]:
        params = {
            "user": settings.yandex_search_folder_id,
            "key": settings.yandex_search_api_key,
            "query": query,
            "l10n": "ru",
            "sortby": "rlv",
            "maxpassages": 1,
            "groupby": f"attr=d.mode=flat.groups-on-page={limit}.docs-in-group=1",
        }

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(settings.yandex_search_endpoint, params=params)

        if response.status_code == 403:
            raise YandexSearchError(
                "Yandex Search API returned 403 Forbidden. "
                "Check YANDEX_SEARCH_API_KEY, YANDEX_SEARCH_FOLDER_ID and API access rights."
            )

        if response.status_code >= 400:
            raise YandexSearchError(
                f"Yandex Search API error: {response.status_code} {response.text[:300]}"
            )

        xml_text = response.text

        import xml.etree.ElementTree as ET

        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError as exc:
            raise YandexSearchError(
                f"Invalid XML from Yandex Search API: {exc}"
            ) from exc

        hits: list[SearchHit] = []
        position = 1

        for group in root.findall(".//group"):
            doc = group.find("doc")
            if doc is None:
                continue

            url = doc.findtext("url")
            title = doc.findtext("title")
            snippet = doc.findtext("headline")

            if not url:
                continue

            normalized = normalize_url(url)
            if should_skip_url(normalized):
                continue

            hits.append(
                SearchHit(
                    url=normalized,
                    title=title,
                    snippet=snippet,
                    position=position,
                )
            )
            position += 1

            if len(hits) >= limit:
                break

        return hits


def get_yandex_search_adapter():
    return MockYandexSearchAdapter()
