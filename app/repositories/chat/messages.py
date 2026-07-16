# app/repositories/chat/messages.py
from typing import Sequence, Optional
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload
from app.repositories.base import BaseRepository
from app.models.chat.messages import ChatMessage

class ChatRepository(BaseRepository):
    """Репозиторий управления сообщениями и вложениями корпоративного мессенджера"""
    
    model = ChatMessage

    async def get_latest_messages(self, limit: int = 50) -> Sequence[ChatMessage]:
        """Загрузка истории чата с предзагрузкой авторов для исключения N+1"""
        stmt = (
            select(ChatMessage)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
            .options(selectinload(ChatMessage.sender))
        )
        result = await self.db.execute(stmt)
        return list(reversed(result.scalars().all()))

    async def get_by_id(self, message_id: int) -> Optional[ChatMessage]:
        """Получить карточку сообщения/вложения по ID"""
        stmt = select(ChatMessage).where(ChatMessage.id == message_id)
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def save_message(self, message: ChatMessage) -> ChatMessage:
        """Сохранение текстовой реплики или метаданных вложения в PostgreSQL"""
        self.db.add(message)
        await self.db.commit()
        await self.db.refresh(message)
        return message
     
    async def mark_foreign_messages_as_read(self, current_user_id: int) -> None:
        """Безопасный перевод всех входящих непрочитанных сообщений в статус READ (SQLAlchemy 2.0)"""
        stmt = text(
            "UPDATE chat_messages SET status = 'READ' "
            "WHERE sender_id != :user_id AND status != 'READ'"
        )
        await self.db.execute(stmt, {"user_id": current_user_id})
        await self.db.commit()

    async def get_own_messages_in_history(self, current_user_id: int, limit: int = 50) -> Sequence[ChatMessage]:
        """Получение списка собственных сообщений из последней истории для перекраски галочек"""
        stmt = (
            select(ChatMessage)
            .where(ChatMessage.sender_id == current_user_id)
            .order_by(ChatMessage.id.desc())
            .limit(limit)
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()