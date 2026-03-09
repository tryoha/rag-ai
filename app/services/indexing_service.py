import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.chunk import DocumentChunk
from app.repositories.chunk_repository import ChunkRepository
from app.repositories.crawl_job_repository import CrawlJobRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.url_repository import UrlRepository
from app.services.chunker import TextChunker
from app.services.crawler import AsyncCrawler, CrawlError
from app.services.embeddings import EmbeddingProvider
from app.services.parser import ContentParser

logger = logging.getLogger(__name__)


def _strip_nul_bytes(value: str | None) -> str | None:
    if value is None:
        return None
    return value.replace("\x00", "")


def _looks_like_binary_garbage(value: str | None) -> bool:
    if not value:
        return True

    sample = value[:4000]
    nul_ratio = sample.count("\x00") / max(len(sample), 1)

    # слишком много управляющих символов
    control_chars = sum(
        1 for ch in sample
        if ord(ch) < 32 and ch not in ("\n", "\r", "\t")
    )
    control_ratio = control_chars / max(len(sample), 1)

    if nul_ratio > 0:
        return True

    if control_ratio > 0.05:
        return True

    return False


class IndexingService:
    def __init__(
        self,
        db: Session,
        embedding_provider: EmbeddingProvider,
    ) -> None:
        self.db = db
        self.embedding_provider = embedding_provider
        self.crawler = AsyncCrawler()
        self.parser = ContentParser()
        self.chunker = TextChunker(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        self.doc_repo = DocumentRepository(db)
        self.chunk_repo = ChunkRepository(db)
        self.job_repo = CrawlJobRepository(db)
        self.url_repo = UrlRepository(db)

    async def process_url(self, url) -> dict:
        url_id = url.id
        normalized_url = url.normalized_url

        job = self.job_repo.create_job(url_id=url_id, status="queued")
        self.job_repo.mark_started(job)

        try:
            result = await self.crawler.fetch(normalized_url)

            raw_html = _strip_nul_bytes(result.html)
            if not raw_html or _looks_like_binary_garbage(raw_html):
                raise ValueError("binary_or_invalid_html")

            parsed = self.parser.parse(raw_html)

            title = _strip_nul_bytes(parsed.title)
            extracted_text = _strip_nul_bytes(parsed.extracted_text)
            cleaned_text = _strip_nul_bytes(parsed.cleaned_text)
            language = _strip_nul_bytes(parsed.language)

            if _looks_like_binary_garbage(extracted_text) or _looks_like_binary_garbage(cleaned_text):
                raise ValueError("binary_or_invalid_parsed_text")

            if not cleaned_text or not cleaned_text.strip():
                raise ValueError("empty_parsed_content")

            fresh_url = self.url_repo.get_by_normalized_url(normalized_url)
            if fresh_url is None:
                raise ValueError(f"url_not_found_after_fetch:{normalized_url}")

            fresh_url.http_status = result.status_code
            fresh_url.last_crawled_at = datetime.now(timezone.utc)

            latest_doc = self.doc_repo.get_latest_by_url_id(url_id)
            if latest_doc and latest_doc.content_hash == result.content_hash:
                fresh_url.crawl_status = "indexed"
                fresh_url.error_message = None
                self.job_repo.mark_success(job)
                self.db.commit()

                return {
                    "url_id": url_id,
                    "url": normalized_url,
                    "status": "unchanged",
                    "document_id": latest_doc.id,
                    "chunks_created": 0,
                }

            document = self.doc_repo.create_document(
                url_id=url_id,
                title=title,
                raw_html=raw_html,
                extracted_text=extracted_text,
                cleaned_text=cleaned_text,
                language=language,
                content_hash=result.content_hash,
                parse_status="parsed",
            )

            self.chunk_repo.delete_by_document_id(document.id)

            chunk_items = self.chunker.chunk_text(cleaned_text)
            if not chunk_items:
                raise ValueError("no_chunks_created")

            embeddings = await self.embedding_provider.embed_texts([item.text for item in chunk_items])

            chunk_models: list[DocumentChunk] = []
            for item, embedding in zip(chunk_items, embeddings, strict=False):
                chunk_models.append(
                    DocumentChunk(
                        document_id=document.id,
                        chunk_index=item.chunk_index,
                        text=item.text,
                        token_estimate=item.token_estimate,
                        embedding=embedding,
                    )
                )

            self.chunk_repo.create_chunks(chunk_models)

            fresh_url.content_hash = result.content_hash
            fresh_url.crawl_status = "indexed"
            fresh_url.error_message = None

            self.job_repo.mark_success(job)
            self.db.commit()

            return {
                "url_id": url_id,
                "url": normalized_url,
                "status": "indexed",
                "document_id": document.id,
                "chunks_created": len(chunk_models),
            }

        except Exception as exc:
            self.db.rollback()

            error_text = str(exc)
            logger.exception(
                "Failed to process url_id=%s url=%s", url_id, normalized_url)

            fresh_url = self.url_repo.get_by_normalized_url(normalized_url)
            if fresh_url is not None:
                fresh_url.last_crawled_at = datetime.now(timezone.utc)

                if isinstance(exc, CrawlError):
                    if "Blocked by robots.txt" in error_text:
                        fresh_url.crawl_status = "blocked"
                        error_type = "blocked_robots"
                    elif "HTTP 403" in error_text:
                        fresh_url.crawl_status = "blocked"
                        error_type = "blocked_http"
                    elif "Unsupported content-type" in error_text:
                        fresh_url.crawl_status = "failed"
                        error_type = "unsupported_content_type"
                    else:
                        fresh_url.crawl_status = "failed"
                        error_type = "crawl_error"
                elif error_text in {"binary_or_invalid_html", "binary_or_invalid_parsed_text"}:
                    fresh_url.crawl_status = "failed"
                    error_type = "binary_content"
                elif error_text == "empty_parsed_content":
                    fresh_url.crawl_status = "failed"
                    error_type = "empty_content"
                elif error_text == "no_chunks_created":
                    fresh_url.crawl_status = "failed"
                    error_type = "chunking_failed"
                else:
                    fresh_url.crawl_status = "failed"
                    error_type = "processing_error"

                fresh_url.error_message = error_text
                self.job_repo.mark_failed(job, error_message=error_text)
                self.db.commit()
            else:
                error_type = "processing_error"

            return {
                "url_id": url_id,
                "url": normalized_url,
                "status": "failed",
                "error_type": error_type,
                "error": error_text,
            }
