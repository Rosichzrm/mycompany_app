import enum
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Enum
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base

class MessageStatus(enum.Enum):
    SENT = "SENT"       # Отправлено (Одна галочка)
    DELIVERED = "DELIVERED" # Получено (Две серые галочки)
    READ = "READ"       # Прочитано (Две зеленые галочки)
    
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    sender_id: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=True)
    message_text: Mapped[Optional[str]] = mapped_column(String(1000), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(tz=timezone.utc))
    
    status: Mapped[MessageStatus] = mapped_column(Enum(MessageStatus), default=MessageStatus.SENT, nullable=False)
    
    # ФИКС ДЛЯ ВЛОЖЕНИЙ: Поля хранения метаданных файлов
    file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    file_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Связи (Relationship)
    sender = relationship("Employee", lazy="joined")
    
    
