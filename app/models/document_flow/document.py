# app/models/document_flow/document.py
from typing import Optional
from sqlalchemy import String, ForeignKey, and_
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base 
from app.models.base import TimestampMixin
from app.models.system.attachment import Attachment

# Наследуем TimestampMixin для автоматического получения id, created_at и updated_at
class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = {"schema": "public"}
    
    # id, created_at и updated_at автоматически и правильно наследуются из TimestampMixin
    
    title: Mapped[str] = mapped_column(String)
    doc_type: Mapped[str] = mapped_column(String)
    status: Mapped[str] = mapped_column(String, default="DRAFT")
    
    # Optional[int] автоматически делает поле NULLABLE в БД
    creator_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("employees.id", ondelete="SET NULL")
    )
    
    # Связь с автором документа. Строго типизируем как Mapped[Optional["Employee"]]
    creator: Mapped[Optional["Employee"]] = relationship(foreign_keys=[creator_id])

    # СВЯЗЬ С ПОЛИМОРФНОЙ МОДЕЛЬЮ ВЛОЖЕНИЙ (SQLAlchemy 2.0):
    # Используем list["Attachment"], так как вложений может быть несколько.
    attachments: Mapped[list["Attachment"]] = relationship(
        primaryjoin=lambda: and_(
            Attachment.entity_id == Document.id, 
            Attachment.entity_type == "document"
        ),
        foreign_keys="[Attachment.entity_id]",
        viewonly=True,
        cascade="all, delete-orphan"
    )


# class DocumentFile(Base):
    # __tablename__ = "document_files"
    
    # # КРИТИЧЕСКИЙ ФИКС: Убрали некорректный кортеж с метаданными. 
    # # Теперь класс наследует реестр автоматически и без ошибок компиляции!
    
    # id = Column(Integer, primary_key=True)
    # document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False)
    # file_name = Column(String, nullable=False)
    # file_path = Column(String, nullable=False)
    # file_size = Column(Integer, nullable=False)
    # file_hash = Column(String, nullable=False)
    # is_original = Column(Boolean, default=True)
    
    # # Добавим и файлу метку времени, это критично для версионирования сканов
    # created_at = Column(DateTime, server_default=func.now(), nullable=False)
    
    # document = relationship("Document", back_populates="files")