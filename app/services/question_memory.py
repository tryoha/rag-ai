from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.repositories.chat_repository import ChatRepository
from app.services.embeddings import EmbeddingProvider
from app.services.vector_search import VectorSearchService


@dataclass
class SimilarQuestionMatch:
    content: str
    score: float


class QuestionMemoryService:
    def __init__(self, db: Session, embedding_provider: EmbeddingProvider) -> None:
        self.db = db
        self.embedding_provider = embedding_provider
        self.chat_repo = ChatRepository(db)

    async def find_similar_recent_question(self, question: str, threshold: float = 0.90) -> SimilarQuestionMatch | None:
        recent = self.chat_repo.get_recent_user_questions(limit=30)
        if not recent:
            return None

        query_emb = await self.embedding_provider.embed_text(question)

        best_match: SimilarQuestionMatch | None = None

        # MVP: грубая проверка через embedding similarity в Python
        # при желании можно вынести в отдельную таблицу question_embeddings
        for msg in recent:
            msg_emb = await self.embedding_provider.embed_text(msg.content)
            score = self._cosine_similarity(query_emb, msg_emb)
            if score >= threshold and (best_match is None or score > best_match.score):
                best_match = SimilarQuestionMatch(content=msg.content, score=score)

        return best_match

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        import math

        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        if na == 0 or nb == 0:
            return 0.0
        return dot / (na * nb)
