from pydantic import BaseModel, ConfigDict
from typing import Optional
from datetime import datetime, timezone

class MaterialBase(BaseModel):
    name: str
    unit: str  # кг, шт, м
    quantity: float = 0.0
    min_stock: float = 0.0

class MaterialCreate(MaterialBase):
    pass

class MaterialOut(MaterialBase):
    now_time = datetime.now(timezone.utc)
    
    id: int
    created_at: now_time

    model_config = ConfigDict(from_attributes=True)