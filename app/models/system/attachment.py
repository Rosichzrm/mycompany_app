# app/models/system/attachment.py
from sqlalchemy import Integer, String, BigInteger
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func
from datetime import datetime
from app.core.database import Base

class Attachment(Base):
    """
    ЕДИНАЯ ПОЛИМОРФНАЯ СВЯЗЬ ФАЙЛОВ:
    Позволяет прикрепить физический файл к ЛЮБОЙ сущности ERP / СЭД.
    """
    __tablename__ = "attachments"
    __table_args__ = {"schema": "public"}

    # Mapped[int] автоматически делает колонку NOT NULL, 
    # а primary_key=True включает автоинкремент (SERIAL/BIGSERIAL в Postgres)
    id: Mapped[int] = mapped_column(primary_key=True)
    
    file_name: Mapped[str] = mapped_column(String)
    file_path: Mapped[str] = mapped_column(String)  # Путь в storage/
    
    # Рекомендую BigInteger вместо Integer для размера файлов (защита от файлов > 2ГБ)
    file_size: Mapped[int] = mapped_column(BigInteger)
    
    file_hash: Mapped[str] = mapped_column(String)  # SHA-256
    
    # В v2.0 дефолтные значения для Python задаются через параметр `default`
    is_original: Mapped[bool] = mapped_column(default=True)
    
    # server_default задает значение на стороне PostgreSQL (CURRENT_TIMESTAMP)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    # ПОЛИМОРФНЫЙ КАРКАС:
    # К какому модулю относится файл (например: 'document', 'warehouse_liquidation', 'project')
    entity_type: Mapped[str] = mapped_column(String, index=True)
    
    # ID записи внутри этого модуля (например: ID документа или ID склада)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)