import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.chat import ChatQueryRequest, ChatQueryResponse
from app.services.chat_service import ChatService
from app.services.embeddings import OllamaEmbeddingProvider
from app.services.ollama_client import OllamaClient, OllamaClientError
from app.services.rag import RagService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/chat", tags=["chat"])


def build_chat_service(db: Session) -> ChatService:
    ollama = OllamaClient()
    embedding_provider = OllamaEmbeddingProvider(ollama)
    rag_service = RagService(
        db=db,
        embedding_provider=embedding_provider,
        ollama_client=ollama,
    )
    return ChatService(db=db, rag_service=rag_service)


@router.post("/query", response_model=ChatQueryResponse)
async def chat_query(
    payload: ChatQueryRequest,
    db: Session = Depends(get_db),
) -> ChatQueryResponse:
    try:
        chat_service = build_chat_service(db)

        result = await chat_service.handle_query(
            message=payload.message,
            search_if_needed=payload.search_if_needed,
            session_id=payload.session_id,
        )
        return ChatQueryResponse(**result)

    except httpx.ReadTimeout as exc:
        logger.exception("Ollama request timed out")
        raise HTTPException(
            status_code=504,
            detail="Ollama generation timed out. Try reducing TOP_K or increasing timeout.",
        ) from exc

    except OllamaClientError as exc:
        logger.exception("Ollama client error")
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    except Exception as exc:
        logger.exception("Chat query failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.post("/query/simple")
async def chat_query_simple(
    payload: ChatQueryRequest,
    db: Session = Depends(get_db),
) -> dict:
    try:
        chat_service = build_chat_service(db)

        result = await chat_service.handle_query(
            message=payload.message,
            search_if_needed=payload.search_if_needed,
            session_id=payload.session_id,
        )

        answer = result["answer"]
        sources = result.get("sources", [])
        metadata = result.get("metadata", {})
        search_meta = metadata.get("search", {})
        crawl_report = search_meta.get("crawl_report", [])
        results_count = search_meta.get("results_count", 0)

        success_count = len(
            [item for item in crawl_report if item.get(
                "status") in {"indexed", "unchanged"}]
        )
        failed_count = len(
            [item for item in crawl_report if item.get("status") == "failed"]
        )

        source_lines: list[str] = []
        for index, source in enumerate(sources[:3], start=1):
            url = source.get("url")
            if url:
                source_lines.append(f"{index}. {url}")

        telegram_text = answer.strip()

        if source_lines:
            telegram_text += "\n\nИсточники:\n" + "\n".join(source_lines)

        telegram_text += (
            "\n\nОбработка источников:\n"
            f"• найдено: {results_count}\n"
            f"• успешно: {success_count}\n"
            f"• с ошибками: {failed_count}"
        )

        telegram_text = telegram_text[:3500]

        return {
            "session_id": result["session_id"],
            "telegram_text": telegram_text,
            "sources": sources,
            "stats": {
                "parsed_successfully": success_count,
                "parse_errors": failed_count,
            },
        }

    except httpx.ReadTimeout as exc:
        logger.exception("Ollama request timed out in /chat/query/simple")
        raise HTTPException(
            status_code=504,
            detail="Ollama generation timed out. Try reducing TOP_K or increasing timeout.",
        ) from exc

    except OllamaClientError as exc:
        logger.exception("Ollama client error in /chat/query/simple")
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    except Exception as exc:
        logger.exception("Simple chat query failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
