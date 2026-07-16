# app\repositories\warehouse.py
from typing import Sequence
from sqlalchemy import select
from app.models import Warehouse
from app.repositories.base import BaseRepository

class WarehouseRepository(BaseRepository[Warehouse]):
    model = Warehouse  # Фиксируем модель для базового класса

    async def get_all_active_warehouses(self) -> Sequence[Warehouse]:
        """Возвращает список всех активных складов предприятия"""
        stmt = select(Warehouse).where(Warehouse.is_active == True).order_by(Warehouse.name.asc())
        return (await self.db.scalars(stmt)).all()