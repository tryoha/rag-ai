from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.repositories.url_repository import UrlRepository
from app.schemas.crawl import CrawlRunRequest, CrawlRunResponse, ReindexRequest
from app.services.embeddings import OllamaEmbeddingProvider
from app.services.indexing_service import IndexingService
from app.services.ollama_client import OllamaClient

router = APIRouter(tags=["crawl"])


@router.post("/crawl/run", response_model=CrawlRunResponse)
async def crawl_run(
    payload: CrawlRunRequest,
    db: Session = Depends(get_db),
) -> CrawlRunResponse:
    url_repo = UrlRepository(db)
    urls = url_repo.get_urls_for_crawl(
        limit=payload.limit,
        status_filter=payload.status_filter,
    )

    ollama = OllamaClient()
    embedding_provider = OllamaEmbeddingProvider(ollama)
    service = IndexingService(db=db, embedding_provider=embedding_provider)

    details: list[dict] = []
    indexed = 0
    failed = 0

    for url in urls:
        result = await service.process_url(url)
        details.append(result)
        if result["status"] in {"indexed", "unchanged"}:
            indexed += 1
        elif result["status"] == "failed":
            failed += 1

    return CrawlRunResponse(
        processed=len(urls),
        indexed=indexed,
        failed=failed,
        details=details,
    )


@router.post("/reindex")
async def reindex(
    payload: ReindexRequest,
    db: Session = Depends(get_db),
) -> dict:
    from app.repositories.document_repository import DocumentRepository

    doc_repo = DocumentRepository(db)
    if payload.document_ids:
        documents = doc_repo.get_documents_by_ids(payload.document_ids)
    elif payload.url_ids:
        documents = doc_repo.get_documents_by_url_ids(payload.url_ids)
    else:
        return {"reindexed": 0, "details": []}

    if payload.delete_existing_chunks:
        doc_repo.delete_document_chunks_by_document_ids(
            [doc.id for doc in documents])

    for doc in documents:
        doc.parse_status = "stale"

    db.commit()
    return {
        "reindexed": len(documents),
        "details": [{"document_id": doc.id, "url_id": doc.url_id} for doc in documents],
    }
