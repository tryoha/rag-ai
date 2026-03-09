from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.url import Url


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_document(
        self,
        *,
        url_id: int,
        title: str | None,
        raw_html: str | None,
        extracted_text: str | None,
        cleaned_text: str | None,
        language: str | None,
        content_hash: str | None,
        parse_status: str,
    ) -> Document:
        document = Document(
            url_id=url_id,
            title=title,
            raw_html=raw_html,
            extracted_text=extracted_text,
            cleaned_text=cleaned_text,
            language=language,
            content_hash=content_hash,
            parse_status=parse_status,
        )
        self.db.add(document)
        self.db.flush()
        return document

    def get_latest_by_url_id(self, url_id: int) -> Document | None:
        stmt = (
            select(Document)
            .where(Document.url_id == url_id)
            .order_by(Document.id.desc())
            .limit(1)
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def list_documents_summary(self) -> list[dict]:
        stmt = (
            select(
                Url.id.label("url_id"),
                Url.normalized_url,
                Url.domain,
                Url.crawl_status,
                Url.last_crawled_at,
                func.max(Document.id).label("latest_document_id"),
                (func.count(Document.id) > 0).label("has_index"),
            )
            .outerjoin(Document, Document.url_id == Url.id)
            .group_by(
                Url.id,
                Url.normalized_url,
                Url.domain,
                Url.crawl_status,
                Url.last_crawled_at,
            )
            .order_by(Url.id.desc())
        )
        rows = self.db.execute(stmt).mappings().all()
        return [dict(row) for row in rows]

    def delete_document_chunks_by_document_ids(self, document_ids: list[int]) -> None:
        from app.models.chunk import DocumentChunk

        self.db.execute(delete(DocumentChunk).where(
            DocumentChunk.document_id.in_(document_ids)))

    def get_documents_by_ids(self, document_ids: list[int]) -> list[Document]:
        stmt = select(Document).where(Document.id.in_(document_ids))
        return list(self.db.execute(stmt).scalars().all())

    def get_documents_by_url_ids(self, url_ids: list[int]) -> list[Document]:
        stmt = select(Document).where(Document.url_id.in_(url_ids))
        return list(self.db.execute(stmt).scalars().all())
