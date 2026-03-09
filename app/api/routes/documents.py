from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.repositories.document_repository import DocumentRepository

router = APIRouter(tags=["documents"])


@router.get("/documents")
async def list_documents(db: Session = Depends(get_db)) -> list[dict]:
    repo = DocumentRepository(db)
    return repo.list_documents_summary()
