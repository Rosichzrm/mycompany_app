# app\schemas\dashboard.py
from pydantic import BaseModel, ConfigDict

class WidgetResponse(BaseModel):
    id: int
    widget_key: str
    title: str
    sort_order: int
    
    # Идеально для Pydantic v2 и автоматического маппинга из SQLAlchemy объектов
    model_config = ConfigDict(from_attributes=True)


class DashboardConfigResponse(BaseModel):
    role: str
    # Заменили импортируемый List на нативный list
    widgets: list[WidgetResponse]


class WidgetUpdateSchema(BaseModel):
    widget_key: str
    is_active: bool
    sort_order: int


class WidgetPlacementUpdateSchema(BaseModel):
    """Схема для валидации изменения сетки размещения виджетов по зонам"""
    # Валидирует маппинг {"SUPER_ADMIN": "zone-analytics", "ACCOUNTANT": "zone-sidebar"}
    placement: dict[str, str]