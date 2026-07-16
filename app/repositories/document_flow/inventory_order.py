# app/repositories/document_flow/inventory_order.py
from typing import Sequence, Optional
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.repositories.base import BaseRepository
from app.models import InventoryOrder

class InventoryOrderRepository(BaseRepository):
    """Репозиторий управления СЭД-приказами созыва инвентаризационных комиссий"""

    async def get_by_id(self, order_id: int) -> Optional[InventoryOrder]:
        """Получение приказа по ID с предзагрузкой связей для исключения N+1"""
        stmt = (
            select(InventoryOrder)
            .where(InventoryOrder.id == order_id)
            .options(
                selectinload(InventoryOrder.warehouse),
                selectinload(InventoryOrder.chairman)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().first()

    async def get_active_orders_for_user(self, user_id: int) -> Sequence[InventoryOrder]:
        """Получение всех активных приказов, где текущий сотрудник является председателем"""
        stmt = (
            select(InventoryOrder)
            .where(InventoryOrder.chairman_id == user_id)
            .options(selectinload(InventoryOrder.warehouse))
            .order_by(InventoryOrder.id.desc())
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def create(self, order_data: dict) -> InventoryOrder:
        """Регистрация нового приказа канцелярии в PostgreSQL"""
        new_order = InventoryOrder(**order_data)
        self.db.add(new_order)
        await self.db.flush() # Получаем сгенерированный базой ID без фиксации транзакции
        return new_order