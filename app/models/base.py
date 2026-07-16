# app/models/base.py
from datetime import datetime
from sqlalchemy import DateTime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

class TimestampMixin:
    """
    Миксин для автоматического добавления временных меток и первичного ключа.
    В SQLAlchemy 2.0 аннотации без Optional/None автоматически создают NOT NULL.
    """
    # sort_order=-2 гарантирует, что id всегда будет первой колонкой в таблице
    id: Mapped[int] = mapped_column(primary_key=True, sort_order=-2)
    
    # timezone=True передается для корректного типа TIMESTAMPTZ в PostgreSQL
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        sort_order=-1
    )
    
    # server_default заполняет поле при INSERT, onupdate обновляет при UPDATE
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        sort_order=-1
    )