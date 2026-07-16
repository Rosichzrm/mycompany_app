# app/models/system/dashboard.py
from typing import Any
from sqlalchemy import String, JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class DashboardWidget(Base):
    """Модель динамических блоков (виджетов) с позиционированием по зонам для ролей"""
    __tablename__ = "dashboard_widgets"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    
    # Идентификатор блока виджета (например, "monthly_report_block")
    widget_key: Mapped[str] = mapped_column(String, unique=True, index=True) 
    
    title: Mapped[str] = mapped_column(String)  # Название блока виджета для отображения
    is_active: Mapped[bool] = mapped_column(default=True)  # Глобальный флаг включения
    sort_order: Mapped[int] = mapped_column(default=0)  # Порядок отображения
    
    # Храним маппинг {"РОЛЬ": "ИМЯ_ЗОНЫ"}. Если роли нет в словаре — виджет ей скрыт!
    placement: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    
class UserWidgetPlacement(Base):
    """Таблица персонального размещения виджетов для конкретных сотрудников"""
    __tablename__ = "user_widget_placements"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    
    employee_id: Mapped[int] = mapped_column(
        ForeignKey("employees.id", ondelete="CASCADE"), 
        index=True
    )
    
    widget_key: Mapped[str] = mapped_column(String(100))  # Например, "monthly_report_block"
    zone: Mapped[str] = mapped_column(String(50))  # zone-analytics, zone-operations, etc.