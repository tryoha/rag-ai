import argparse
import asyncio
import logging

from app.core.logging import configure_logging
from app.db.session import SessionLocal
from app.repositories.url_repository import UrlRepository
from app.services.embeddings import OllamaEmbeddingProvider
from app.services.indexing_service import IndexingService
from app.services.ollama_client import OllamaClient

logger = logging.getLogger(__name__)


async def run_worker(limit: int, statuses: list[str]) -> None:
    db = SessionLocal()
    try:
        url_repo = UrlRepository(db)
        urls = url_repo.get_urls_for_crawl(limit=limit, status_filter=statuses)

        ollama = OllamaClient()
        embedding_provider = OllamaEmbeddingProvider(ollama)
        service = IndexingService(db=db, embedding_provider=embedding_provider)

        for url in urls:
            result = await service.process_url(url)
            logger.info("Processed: %s", result)
    finally:
        db.close()


def main() -> None:
    configure_logging()

    parser = argparse.ArgumentParser(description="Crawler/indexer worker")
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--statuses", nargs="+",
                        default=["new", "queued", "stale"])
    args = parser.parse_args()

    asyncio.run(run_worker(limit=args.limit, statuses=args.statuses))


if __name__ == "__main__":
    main()
