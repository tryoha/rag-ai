from datetime import datetime

from pydantic import BaseModel, Field


class SearchFetchRequest(BaseModel):
    query: str = Field(min_length=1)
    limit: int = Field(default=10, ge=1, le=50)


class SearchResultItem(BaseModel):
    url_id: int
    url: str
    title: str | None = None
    snippet: str | None = None
    position: int


class SearchFetchResponse(BaseModel):
    search_query_id: int
    query: str
    results: list[SearchResultItem]


class SearchQueryOut(BaseModel):
    id: int
    query_text: str
    source: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
