from collections import OrderedDict
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import settings
from app.services.embeddings import EmbeddingProvider
from app.services.ollama_client import OllamaClient
from app.services.vector_search import RetrievedChunk, VectorSearchService


@dataclass
class RagAnswer:
    answer: str
    sources: list[dict]
    retrieved_chunks: list[RetrievedChunk]


class RagService:
    def __init__(
        self,
        db: Session,
        embedding_provider: EmbeddingProvider,
        ollama_client: OllamaClient,
    ) -> None:
        self.db = db
        self.embedding_provider = embedding_provider
        self.ollama_client = ollama_client
        self.vector_search = VectorSearchService(db)

    @staticmethod
    def build_system_prompt() -> str:
        return (
            "Ты — AI ассистент, отвечающий строго на текущий вопрос пользователя.\n"
            "Используй только факты из переданного контекста.\n"
            "Не подменяй вопрос другим.\n"
            "Не используй информацию из предыдущих диалогов, если она не относится к текущему вопросу.\n"
            "Если контекст не соответствует вопросу, прямо скажи, что релевантной информации недостаточно.\n"
            "Не добавляй список источников в тело ответа — они вернутся отдельно.\n"
            "Отвечай кратко, предметно, по делу."
        )

    @staticmethod
    def build_user_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
        context_blocks: list[str] = []
        for idx, chunk in enumerate(chunks, start=1):
            context_blocks.append(
                f"[Контекст {idx}]\n"
                f"URL: {chunk.url}\n"
                f"Title: {chunk.title or 'N/A'}\n"
                f"Content:\n{chunk.chunk_text[:1200]}"
            )

        context = "\n\n---\n\n".join(
            context_blocks) if context_blocks else "Контекст не найден."

        return (
            f"Вопрос пользователя:\n{question}\n\n"
            f"Контекст:\n{context}\n\n"
            "Сначала дай прямой ответ на вопрос.\n"
            "Потом, если уместно, кратко объясни практическое применение.\n"
            "Если контекст слабый — явно напиши это."
        )

    async def answer_question(
        self,
        question: str,
        top_k: int | None = None,
        document_ids: list[int] | None = None,
    ) -> RagAnswer:
        query_embedding = await self.embedding_provider.embed_text(question)

        raw_chunks = self.vector_search.search_similar_chunks(
            query_embedding=query_embedding,
            top_k=(top_k or settings.top_k) * 3,
            document_ids=document_ids,
        )

        chunks: list[RetrievedChunk] = []
        seen_urls: set[str] = set()

        for chunk in raw_chunks:
            if chunk.url in seen_urls:
                continue
            seen_urls.add(chunk.url)
            chunks.append(chunk)
            if len(chunks) >= (top_k or settings.top_k):
                break

        answer = await self.ollama_client.chat(
            system_prompt=self.build_system_prompt(),
            user_prompt=self.build_user_prompt(question, chunks),
        )

        sources = [
            {
                "url": chunk.url,
                "title": chunk.title,
                "score": round(chunk.score, 4),
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
            }
            for chunk in chunks
        ]

        return RagAnswer(
            answer=answer,
            sources=sources,
            retrieved_chunks=chunks,
        )
