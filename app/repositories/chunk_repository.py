from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.chunk import DocumentChunk


class ChunkRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_chunks(self, chunks: list[DocumentChunk]) -> list[DocumentChunk]:
        self.db.add_all(chunks)
        self.db.flush()
        return chunks

    def delete_by_document_id(self, document_id: int) -> None:
        self.db.execute(delete(DocumentChunk).where(
            DocumentChunk.document_id == document_id))

    def get_by_document_id(self, document_id: int) -> list[DocumentChunk]:
        stmt = select(DocumentChunk).where(DocumentChunk.document_id ==
                                           document_id).order_by(DocumentChunk.chunk_index)
        return list(self.db.execute(stmt).scalars().all())
