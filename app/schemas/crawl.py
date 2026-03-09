from pydantic import BaseModel, Field


class CrawlRunRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=100)
    status_filter: list[str] = Field(default_factory=lambda: [
                                     "new", "queued", "stale"])


class CrawlRunResponse(BaseModel):
    processed: int
    indexed: int
    failed: int
    details: list[dict]


class ReindexRequest(BaseModel):
    document_ids: list[int] | None = None
    url_ids: list[int] | None = None
    delete_existing_chunks: bool = True
