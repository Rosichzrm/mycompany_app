# app\schemas\inventory.py
from datetime import datetime
from pydantic import BaseModel, computed_field, ConfigDict, Field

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
    Маппим id сотрудника напрямую, так как связь secondary возвращает Employee.
    """
    id: int
    first_name: str
    last_name: str
    
    # Расчетные/дефолтные поля для прохождения валидации Pydantic v2
    @computed_field
    @property
    def employee_id(self) -> int:
        return self.id

    @computed_field
    @property
    def is_signed(self) -> bool:
        return False

    @computed_field
    @property
    def signed_at(self) -> datetime | None:
        return None

    model_config = ConfigDict(from_attributes=True)


# --- Основная схема ответа сессии инвентаризации ---

class InventorySessionResponse(BaseModel):
    """Полная информация о сессии инвентаризации для API"""
    id: int
    warehouse_id: int
    status: str  # "draft" или "completed"
    
    # СТРОГИЙ ФИКС: Поле переименовано в creator_id, либо добавлен validation_alias, 
    # чтобы Pydantic v2 автоматически читал его из поля creator_id объекта SQLAlchemy ORM.
    creator_id: int = Field(validation_alias="creator_id")
    
    created_at: datetime
    updated_at: datetime
    
    # Заменили устаревший List на нативный list[]
    items: list[InventoryItemResponse]
    
    # Добавили алиас на случай, если связь в модели названа commission_members
    commission: list[InventoryCommissionMember] = Field(validation_alias="commission_members")

    model_config = ConfigDict(from_attributes=True)