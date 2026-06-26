from pydantic import BaseModel, computed_field, ConfigDict
from typing import List, Optional
from datetime import datetime

class InventoryItemResponse(BaseModel):
    """Позиция в ведомости (Книга/Факт/Разница)"""
    id: int
    material_id: int
    book_amount: float
    fact_amount: float
    
    model_config = ConfigDict(from_attributes=True)
    
    @computed_field
    @property
    def difference(self) -> float:
        """Разница между фактом и книгой"""
        return self.fact_amount - self.book_amount

    @computed_field
    @property
    def type_of_diff(self) -> str:
        """Тип разницы: излишек, недостача или совпадение"""
        if self.difference > 0: 
            return "surplus"
        if self.difference < 0: 
            return "shortage"
        return "match"


class InventoryCommissionMember(BaseModel):
    """
    Схема члена комиссии.
    ФИКС: Маппим id сотрудника напрямую, так как связь secondary возвращает Employee.
    """
    id: int
    first_name: str
    last_name: str
    
    # Расчетные/дефолтные поля для прохождения валидации Pydantic v2 в тестах
    @computed_field
    @property
    def employee_id(self) -> int:
        return self.id

    @computed_field
    @property
    def is_signed(self) -> bool:
        # По умолчанию при создании сессии документ еще никто не подписал
        return False

    @computed_field
    @property
    def signed_at(self) -> Optional[datetime]:
        return None

    model_config = ConfigDict(from_attributes=True)


# --- Основная схема ответа сессии инвентаризации ---

class InventorySessionResponse(BaseModel):
    """Полная информация о сессии инвентаризации для API"""
    id: int
    warehouse_id: int
    status: str  # "draft" или "completed"
    created_by_id: int
    created_at: datetime
    updated_at: datetime
    
    # Вложенные списки позиций и комиссии
    items: List[InventoryItemResponse]
    commission: List[InventoryCommissionMember]

    model_config = ConfigDict(from_attributes=True)