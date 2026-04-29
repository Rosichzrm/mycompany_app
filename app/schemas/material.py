from pydantic import BaseModel
from typing import Optional
from datetime import datetime

class MaterialBase(BaseModel):
    name: str
    unit: str  # кг, шт, м
    quantity: float = 0.0
    min_stock: float = 0.0

class MaterialCreate(MaterialBase):
    pass

class MaterialOut(MaterialBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True # Позволяет Pydantic работать с моделями SQLAlchemy