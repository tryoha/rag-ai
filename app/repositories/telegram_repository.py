from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.telegram_binding import TelegramChatBinding


class TelegramBindingRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_chat_id(self, telegram_chat_id: int) -> TelegramChatBinding | None:
        stmt = select(TelegramChatBinding).where(
            TelegramChatBinding.telegram_chat_id == telegram_chat_id
        )
        return self.db.execute(stmt).scalar_one_or_none()

    def create_binding(
        self,
        *,
        telegram_chat_id: int,
        telegram_username: str | None,
        app_session_id: int,
    ) -> TelegramChatBinding:
        item = TelegramChatBinding(
            telegram_chat_id=telegram_chat_id,
            telegram_username=telegram_username,
            app_session_id=app_session_id,
        )
        self.db.add(item)
        self.db.flush()
        return item
