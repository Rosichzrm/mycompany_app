# app/models/system/audit.py
from datetime import datetime, timezone
from typing import Any, Optional
from sqlalchemy import ForeignKey, String, JSON
from sqlalchemy.orm import relationship, Mapped, mapped_column
from app.core.database import Base
from app.models.base import TimestampMixin

class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"

    # id: Mapped[int] уже есть в TimestampMixin, но если вы хотите переопределить его
    # с явным index=True, оставляем строку ниже. Параметр sort_order поместит его самым первым.
    id: Mapped[int] = mapped_column(primary_key=True, index=True, sort_order=-2)
    
    # Использование Optional или | None автоматически делает поле NULLABLE в БД
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))
    
    operator_fio: Mapped[str] = mapped_column(String)   # Фиксируем ФИО на момент операции
    operator_role: Mapped[str] = mapped_column(String)  # Должность/Роль на момент операции
    action: Mapped[str] = mapped_column(String)         # Тип действия: "CREATE_MATERIAL" и др.
    
    details: Mapped[Optional[str]] = mapped_column(String) # Описание
    
    # Вместо datetime.utcnow (deprecated в Python 3.12+) используем timezone-aware дефолт.
    # Обратите внимание: поле created_at переопределяет созданное в TimestampMixin.
    created_at: Mapped[datetime] = mapped_column(
        # default=lambda: datetime.now(timezone.utc), 
        sort_order=-1
    )
    
    # JSON в PostgreSQL автоматически мапится в тип JSON/JSONB. Любые dict/list типизируем как Any.
    payload: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON)

    # В SQLAlchemy 2.0 связи также строго типизируются через Mapped
    user: Mapped["Employee"] = relationship()
