# app/models/document_flow/workflow.py
import sqlalchemy as sa
from datetime import datetime
from typing import Optional
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from app.models.base import TimestampMixin


# 1. Шаблоны маршрутов (Конструктор для Админа)
class RouteTemplate(TimestampMixin, Base):
    __tablename__ = "route_templates"
    
    # id, created_at, updated_at наследуются из TimestampMixin
    name: Mapped[str] = mapped_column(String)  # Например: "Согласование договоров > 500к"
    document_type: Mapped[str] = mapped_column(String)  # Тип: 'contract', 'torg13', 'leave'
    is_active: Mapped[bool] = mapped_column(default=True)


class RouteStepTemplate(Base):
    __tablename__ = "route_step_templates"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey("route_templates.id"))
    step_order: Mapped[int] = mapped_column(sa.Integer)  # Порядковый номер шага (1, 2, 3...)
    
    assigned_role: Mapped[Optional[str]] = mapped_column(String)  # Роль (например, ACCOUNTANT)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))  # Конкретный человек
    step_type: Mapped[str] = mapped_column(String, default="SIGN")  # ACTION или SIGN
    condition_expression: Mapped[Optional[str]] = mapped_column(String)  # Например: "document.amount > 500000"


# 2. Живой процесс согласования документа
class DocumentWorkflowStep(TimestampMixin, Base):
    __tablename__ = "document_workflow_steps"
    
    # id, created_at, updated_at наследуются из TimestampMixin
    document_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("public.documents.id", ondelete="CASCADE")
    )
    step_order: Mapped[int] = mapped_column(sa.Integer)
    
    assigned_role: Mapped[Optional[str]] = mapped_column(String)
    assigned_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))
    
    status: Mapped[str] = mapped_column(String, default="PENDING")  # PENDING, ACTIVE, APPROVED, REJECTED
    comment: Mapped[Optional[str]] = mapped_column(Text)  # Причина отказа или примечание
    
    action_by: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))  # Кто реально нажал
    action_at: Mapped[Optional[datetime]] = mapped_column(sa.DateTime(timezone=True))
    
    # Строгая типизация связи в v2.0
    action_by_user: Mapped[Optional["Employee"]] = relationship(foreign_keys=[action_by])