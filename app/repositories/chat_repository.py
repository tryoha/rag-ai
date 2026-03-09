from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.chat import ChatMessage, ChatSession, TrainingDataset


class ChatRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create_session(self) -> ChatSession:
        session = ChatSession()
        self.db.add(session)
        self.db.flush()
        return session

    def get_session(self, session_id: int) -> ChatSession | None:
        stmt = select(ChatSession).where(ChatSession.id == session_id)
        return self.db.execute(stmt).scalar_one_or_none()

    def add_message(
        self,
        *,
        session_id: int,
        role: str,
        content: str,
        sources_json: dict | list | None = None,
    ) -> ChatMessage:
        message = ChatMessage(
            session_id=session_id,
            role=role,
            content=content,
            sources_json=sources_json,
        )
        self.db.add(message)
        self.db.flush()
        return message

    def add_training_example(
        self,
        *,
        source_type: str,
        input_text: str,
        output_text: str | None,
        metadata_json: dict | list | None = None,
        is_validated: bool = False,
    ) -> TrainingDataset:
        item = TrainingDataset(
            source_type=source_type,
            input_text=input_text,
            output_text=output_text,
            metadata_json=metadata_json,
            is_validated=is_validated,
        )
        self.db.add(item)
        self.db.flush()
        return item

    def get_recent_user_questions(self, limit: int = 50) -> list[ChatMessage]:
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.role == "user")
            .order_by(desc(ChatMessage.created_at))
            .limit(limit)
        )
        return list(self.db.execute(stmt).scalars().all())
