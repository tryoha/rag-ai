from sqlalchemy.orm import Session

from app.core.config import settings
from app.repositories.search_repository import SearchRepository
from app.repositories.url_repository import UrlRepository
from app.services.url_utils import normalize_url, should_skip_url
from app.services.search_adapter import (
    MockYandexSearchAdapter,
    YandexSearchError,
    get_yandex_search_adapter,
)


class SearchService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.url_repo = UrlRepository(db)
        self.search_repo = SearchRepository(db)
        # self.adapter = get_yandex_search_adapter()
        from app.services.search_adapter import get_search_adapter

        self.adapter = get_search_adapter()

    async def fetch_and_store(self, query: str, limit: int) -> tuple[int, list[dict]]:
        try:
            search_query = self.search_repo.create_search_query(
                query_text=query,
                source=settings.search_source_name,
                status="completed",
            )

            try:
                hits = await self.adapter.search(query=query, limit=limit)
            except YandexSearchError:
                fallback = MockYandexSearchAdapter()
                hits = await fallback.search(query=query, limit=limit)

            results: list[dict] = []
            seen: set[str] = set()

            for hit in hits:
                normalized_url = normalize_url(hit.url)
                if normalized_url in seen or should_skip_url(normalized_url):
                    continue
                seen.add(normalized_url)

                url = self.url_repo.upsert_url(
                    original_url=hit.url, normalized_url=normalized_url
                )

                self.search_repo.create_search_result(
                    search_query_id=search_query.id,
                    url_id=url.id,
                    title=hit.title,
                    snippet=hit.snippet,
                    position=hit.position,
                )

                if url.crawl_status == "new":
                    url.crawl_status = "queued"

                results.append(
                    {
                        "url_id": url.id,
                        "url": url.normalized_url,
                        "title": hit.title,
                        "snippet": hit.snippet,
                        "position": hit.position,
                    }
                )

            self.db.commit()
            return search_query.id, results
        except Exception:
            self.db.rollback()
            raise
