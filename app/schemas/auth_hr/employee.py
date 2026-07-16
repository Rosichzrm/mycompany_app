# app\schemas\employee.py
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field

class InventorySessionShort(BaseModel):
    """Краткая информация об инвентаризации для профиля сотрудника"""
    id: int
    warehouse_id: int
    status: str
    
    # СТРОГИЙ ФИКС: Поле типизировано как datetime. 
    # default_factory гарантирует генерацию свежего таймстампа UTC при создании объекта.
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    model_config = ConfigDict(from_attributes=True)


class EmployeeProfileResponse(BaseModel):
    """Полный профиль сотрудника с его зонами ответственности"""
    id: int
    first_name: str
    last_name: str
    position: str
    
    # Заменили импортируемый List на нативный list
    inventory_sessions: list[InventorySessionShort]

    model_config = ConfigDict(from_attributes=True)