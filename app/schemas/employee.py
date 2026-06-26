from pydantic import BaseModel, ConfigDict
from typing import List
from datetime import datetime, timezone  # ФИКС: Обязательно добавляем импорт datetime

class InventorySessionShort(BaseModel):
    """Краткая информация об инвентаризации для профиля сотрудника"""
    
    now_time = datetime.now(timezone.utc)
    
    id: int
    warehouse_id: int
    status: str
    created_at: now_time

    model_config = ConfigDict(from_attributes=True)


class EmployeeProfileResponse(BaseModel):
    """Полный профиль сотрудника с его зонами ответственности"""
    id: int
    first_name: str
    last_name: str
    position: str
    
    # Список инвентаризаций, где он числится в комиссии
    inventory_sessions: List[InventorySessionShort]

    model_config = ConfigDict(from_attributes=True)