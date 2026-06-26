# app/models/dashboard.py
from sqlalchemy import Column, Integer, String, Boolean, JSON, ForeignKey
from app.core.database import Base
  
class DashboardWidget(Base):
    """Модель динамических блоков (виджетов) с позиционированием по зонам для ролей"""
    __tablename__ = "dashboard_widgets"

    id = Column(Integer, primary_key=True, index=True)
    widget_key = Column(String, unique=True, nullable=False, index=True) # Идентификатор блока виджета (например, "monthly_report_block")
    title = Column(String, nullable=False)                               # Название блока виджета для отображения
    is_active = Column(Boolean, default=True, nullable=False)            # Глобальный флаг включения блока виджета
    sort_order = Column(Integer, default=0, nullable=False)              # Порядок отображения на экране блока виджета
    
    # СТАЛО: Храним маппинг {"РОЛЬ": "ИМЯ_ЗОНЫ"}. Если роли нет в словаре — виджет ей скрыт!
    placement = Column(JSON, default={}, nullable=False)
    
class UserWidgetPlacement(Base):
    """Таблица персонального размещения виджетов для конкретных сотрудников"""
    __tablename__ = "user_widget_placements"

    id = Column(Integer, primary_key=True, index=True)
    employee_id = Column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True)
    widget_key = Column(String(100), nullable=False)  # Например, "monthly_report_block"
    zone = Column(String(50), nullable=False)        # zone-analytics, zone-operations, zone-forms, zone-sidebar