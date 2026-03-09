import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.search import SearchFetchRequest, SearchFetchResponse
from app.services.search_service import SearchService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/search", tags=["search"])


@router.post("/fetch", response_model=SearchFetchResponse)
async def fetch_search(
    payload: SearchFetchRequest,
    db: Session = Depends(get_db),
) -> SearchFetchResponse:
    try:
        service = SearchService(db)
        search_query_id, results = await service.fetch_and_store(
            query=payload.query,
            limit=payload.limit,
        )
        return SearchFetchResponse(
            search_query_id=search_query_id,
            query=payload.query,
            results=results,
        )
    except Exception as exc:
        logger.exception("Search fetch failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
