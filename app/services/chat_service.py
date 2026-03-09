import logging

from sqlalchemy.orm import Session

from app.core.config import settings
from app.repositories.chat_repository import ChatRepository
from app.repositories.url_repository import UrlRepository
from app.services.embeddings import OllamaEmbeddingProvider
from app.services.indexing_service import IndexingService
from app.services.ollama_client import OllamaClient
from app.services.rag import RagService
from app.services.search_service import SearchService

logger = logging.getLogger(__name__)


class ChatService:
    def __init__(
        self,
        db: Session,
        rag_service: RagService,
    ) -> None:
        self.db = db
        self.rag_service = rag_service
        self.chat_repo = ChatRepository(db)
        self.search_service = SearchService(db)
        self.url_repo = UrlRepository(db)

    async def handle_query(
        self,
        *,
        message: str,
        search_if_needed: bool,
        session_id: int | None,
    ) -> dict:
        session = self.chat_repo.get_session(
            session_id) if session_id else None
        if session is None:
            session = self.chat_repo.create_session()

        self.chat_repo.add_message(
            session_id=session.id,
            role="user",
            content=message,
            sources_json=None,
        )

        search_metadata: dict = {
            "performed": False,
            "results_count": 0,
            "search_query_id": None,
            "crawl_report": [],
            "successful_document_ids": [],
        }

        successful_document_ids: list[int] = []
        crawl_report: list[dict] = []
        results: list[dict] = []
        search_query_id: int | None = None

        if search_if_needed:
            search_query_id, results = await self.search_service.fetch_and_store(
                query=message,
                limit=settings.search_limit,
            )

            ollama = OllamaClient()
            embedding_provider = OllamaEmbeddingProvider(ollama)
            indexing_service = IndexingService(
                db=self.db,
                embedding_provider=embedding_provider,
            )

            urls_to_process = self.url_repo.get_urls_for_inline_crawl(
                search_query_id=search_query_id,
                limit=settings.inline_crawl_limit,
                ttl_days=settings.recrawl_ttl_days,
            )

            logger.info(
                "inline crawl start | query=%s | search_results=%s | selected_for_crawl=%s",
                message,
                len(results),
                len(urls_to_process),
            )

            for url in urls_to_process:
                result = await indexing_service.process_url(url)
                crawl_report.append(result)

                if result.get("status") in {"indexed", "unchanged"} and result.get("document_id"):
                    successful_document_ids.append(int(result["document_id"]))

            logger.info(
                "inline crawl summary | query=%s | search_results=%s | attempted=%s | success=%s | failed=%s",
                message,
                len(results),
                len(crawl_report),
                len([x for x in crawl_report if x.get(
                    "status") in {"indexed", "unchanged"}]),
                len([x for x in crawl_report if x.get("status") == "failed"]),
            )
            logger.info("inline crawl details | query=%s | details=%s",
                        message, crawl_report)

            search_metadata = {
                "performed": True,
                "results_count": len(results),
                "search_query_id": search_query_id,
                "crawl_report": crawl_report,
                "successful_document_ids": successful_document_ids,
            }

        if search_if_needed and len(successful_document_ids) == 0:
            answer = (
                "Не удалось собрать достаточно релевантных и доступных источников для ответа. "
                "Часть сайтов не открылась, была запрещена robots.txt или не дала пригодного текста."
            )

            self.chat_repo.add_message(
                session_id=session.id,
                role="assistant",
                content=answer,
                sources_json=[],
            )

            self.chat_repo.add_training_example(
                source_type="chat_turn",
                input_text=message,
                output_text=answer,
                metadata_json={
                    "session_id": session.id,
                    "sources": [],
                    "search": search_metadata,
                },
                is_validated=False,
            )

            self.db.commit()

            return {
                "session_id": session.id,
                "answer": answer,
                "sources": [],
                "metadata": {
                    "search": search_metadata,
                    "retrieved_chunks": 0,
                },
            }

        rag_result = await self.rag_service.answer_question(
            message,
            document_ids=successful_document_ids if search_if_needed else None,
        )

        self.chat_repo.add_message(
            session_id=session.id,
            role="assistant",
            content=rag_result.answer,
            sources_json=rag_result.sources,
        )

        self.chat_repo.add_training_example(
            source_type="chat_turn",
            input_text=message,
            output_text=rag_result.answer,
            metadata_json={
                "session_id": session.id,
                "sources": rag_result.sources,
                "search": search_metadata,
            },
            is_validated=False,
        )

        self.db.commit()

        return {
            "session_id": session.id,
            "answer": rag_result.answer,
            "sources": rag_result.sources,
            "metadata": {
                "search": search_metadata,
                "retrieved_chunks": len(rag_result.retrieved_chunks),
            },
        }
