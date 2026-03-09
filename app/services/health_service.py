from sqlalchemy import text
from sqlalchemy.orm import Session

from app.services.ollama_client import OllamaClient


class HealthService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.ollama = OllamaClient()

    async def check(self) -> dict:
        db_ok = False
        try:
            self.db.execute(text("SELECT 1"))
            db_ok = True
        except Exception:
            db_ok = False

        try:
            ollama_ok = await self.ollama.health()
        except Exception:
            ollama_ok = False

        return {
            "api": True,
            "db": db_ok,
            "ollama": ollama_ok,
            "redis": None,
        }
