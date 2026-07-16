# app\schemas\material.py
from datetime import datetime, timezone
from pydantic import BaseModel, ConfigDict, Field

class MaterialBase(BaseModel):
    name: str
    unit: str  # кг, шт, м
    quantity: float = 0.0
    min_stock: float = 0.0


class MaterialCreate(MaterialBase):
    pass


class MaterialOut(MaterialBase):
    id: int
    
    # СТРОГИЙ ФИКС: Поле корректно типизировано как datetime.
    # default_factory гарантирует генерацию актуального таймстампа UTC при валидации
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    # Настройка для автоматического чтения атрибутов из моделей SQLAlchemy
    model_config = ConfigDict(from_attributes=True)