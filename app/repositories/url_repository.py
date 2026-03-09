from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.models.search import SearchResult
from app.models.url import Url


class UrlRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_normalized_url(self, normalized_url: str) -> Url | None:
        stmt: Select[tuple[Url]] = select(Url).where(
            Url.normalized_url == normalized_url)
        return self.db.execute(stmt).scalar_one_or_none()

    def upsert_url(self, original_url: str, normalized_url: str) -> Url:
        existing = self.get_by_normalized_url(normalized_url)
        domain = urlparse(normalized_url).netloc.lower()

        if existing:
            existing.last_seen_at = datetime.now(timezone.utc)
            existing.original_url = original_url
            if existing.crawl_status == "failed":
                existing.crawl_status = "stale"
            self.db.add(existing)
            self.db.flush()
            return existing

        url = Url(
            normalized_url=normalized_url,
            original_url=original_url,
            domain=domain,
            crawl_status="new",
        )
        self.db.add(url)
        self.db.flush()
        return url

    def get_urls_for_crawl(self, limit: int, status_filter: list[str]) -> list[Url]:
        stmt = (
            select(Url)
            .where(Url.crawl_status.in_(status_filter))
            .order_by(Url.last_crawled_at.asc().nullsfirst(), Url.id.asc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def list_urls(self, limit: int = 100) -> list[Url]:
        stmt = select(Url).order_by(Url.id.desc()).limit(limit)
        return list(self.db.execute(stmt).scalars().all())

    def get_urls_by_search_query(self, search_query_id: int, limit: int) -> list[Url]:
        stmt = (
            select(Url)
            .join(SearchResult, SearchResult.url_id == Url.id)
            .where(SearchResult.search_query_id == search_query_id)
            .order_by(SearchResult.position.asc())
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())

    def get_urls_for_inline_crawl(
        self,
        search_query_id: int,
        limit: int,
        ttl_days: int,
    ) -> list[Url]:
        fresh_threshold = datetime.now(timezone.utc) - timedelta(days=ttl_days)

        stmt = (
            select(Url)
            .join(SearchResult, SearchResult.url_id == Url.id)
            .where(SearchResult.search_query_id == search_query_id)
            .order_by(SearchResult.position.asc())
        )

        urls = list(self.db.execute(stmt).scalars().all())
        selected: list[Url] = []

        for url in urls:
            if (
                url.crawl_status == "indexed"
                and url.last_crawled_at is not None
                and url.last_crawled_at >= fresh_threshold
            ):
                continue

            selected.append(url)

            if len(selected) >= limit:
                break

        return selected
