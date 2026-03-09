from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


@dataclass
class RetrievedChunk:
    chunk_id: int
    document_id: int
    url_id: int
    url: str
    title: str | None
    chunk_text: str
    score: float


class VectorSearchService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def search_similar_chunks(
        self,
        query_embedding: list[float],
        top_k: int,
        document_ids: list[int] | None = None,
    ) -> list[RetrievedChunk]:
        embedding_str = "[" + ",".join(str(x) for x in query_embedding) + "]"

        if document_ids:
            sql = text(
                """
                SELECT
                    dc.id AS chunk_id,
                    dc.document_id AS document_id,
                    d.url_id AS url_id,
                    u.normalized_url AS url,
                    d.title AS title,
                    dc.text AS chunk_text,
                    1 - (dc.embedding <=> CAST(:embedding AS vector)) AS score
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                JOIN urls u ON u.id = d.url_id
                WHERE dc.embedding IS NOT NULL
                  AND dc.document_id = ANY(:document_ids)
                ORDER BY dc.embedding <=> CAST(:embedding AS vector)
                LIMIT :top_k
                """
            )
            rows = self.db.execute(
                sql,
                {
                    "embedding": embedding_str,
                    "top_k": top_k,
                    "document_ids": document_ids,
                },
            ).mappings().all()
        else:
            sql = text(
                """
                SELECT
                    dc.id AS chunk_id,
                    dc.document_id AS document_id,
                    d.url_id AS url_id,
                    u.normalized_url AS url,
                    d.title AS title,
                    dc.text AS chunk_text,
                    1 - (dc.embedding <=> CAST(:embedding AS vector)) AS score
                FROM document_chunks dc
                JOIN documents d ON d.id = dc.document_id
                JOIN urls u ON u.id = d.url_id
                WHERE dc.embedding IS NOT NULL
                ORDER BY dc.embedding <=> CAST(:embedding AS vector)
                LIMIT :top_k
                """
            )
            rows = self.db.execute(
                sql,
                {"embedding": embedding_str, "top_k": top_k},
            ).mappings().all()

        return [
            RetrievedChunk(
                chunk_id=row["chunk_id"],
                document_id=row["document_id"],
                url_id=row["url_id"],
                url=row["url"],
                title=row["title"],
                chunk_text=row["chunk_text"],
                score=float(row["score"]),
            )
            for row in rows
        ]
