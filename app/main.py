from fastapi import FastAPI

from app.api.routes.chat import router as chat_router
from app.api.routes.crawl import router as crawl_router
from app.api.routes.documents import router as documents_router
from app.api.routes.health import router as health_router
from app.api.routes.search import router as search_router
from app.core.config import settings
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
)

app.include_router(health_router)
app.include_router(search_router)
app.include_router(chat_router)
app.include_router(crawl_router)
app.include_router(documents_router)


@app.get("/")
async def root() -> dict:
    return {
        "name": settings.app_name,
        "env": settings.app_env,
        "status": "ok",
    }
