from datetime import datetime

from pydantic import BaseModel


class DocumentListItem(BaseModel):
    url_id: int
    normalized_url: str
    domain: str
    crawl_status: str
    last_crawled_at: datetime | None
    has_index: bool
    latest_document_id: int | None

    model_config = {"from_attributes": True}
