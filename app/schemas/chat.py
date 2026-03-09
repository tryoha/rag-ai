from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ChatQueryRequest(BaseModel):
    message: str = Field(min_length=1)
    search_if_needed: bool = True
    session_id: int | None = None
    telegram_chat_id: int | None = None
    telegram_username: str | None = None


class SourceItem(BaseModel):
    url: str
    title: str | None = None
    score: float | None = None
    chunk_id: int | None = None
    document_id: int | None = None


class ChatQueryResponse(BaseModel):
    session_id: int
    answer: str
    sources: list[SourceItem]
    metadata: dict[str, Any]


class ChatMessageOut(BaseModel):
    id: int
    role: str
    content: str
    sources_json: dict | list | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
