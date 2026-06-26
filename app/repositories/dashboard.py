from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from sqlalchemy.orm import joinedload, selectinload
from typing import List, Optional

from app.models.dashboard import DashboardWidget
from app.models.inventory import InventoryOrder, InventorySession
from app.models.warehouse import WarehouseDeleteRequest, Stock, Warehouse

class DashboardRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_active_widgets(self) -> List[DashboardWidget]:
        """Извлекает все активные виджеты из БД"""
        stmt = select(DashboardWidget).where(DashboardWidget.is_active == True)
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_user_inventory_orders(self, user_id: int) -> List[InventoryOrder]:
        """Находит активные приказы инвентаризации, где пользователь состоит в комиссии (JSONB-поиск)"""
        stmt = (
            select(InventoryOrder)
            .where(
                InventoryOrder.is_active == True,
                text(f"(chairman_id = {user_id} OR commission_members::jsonb @> '[{user_id}]')")
            )
            .options(joinedload(InventoryOrder.warehouse))
        )
        res = await self.db.execute(stmt)
        return list(res.scalars().all())

    async def get_active_inventories_count(self) -> int:
        """Считает количество ведомостей в статусе active"""
        stmt = select(func.count(InventorySession.id)).where(InventorySession.status == "active")
        res = await self.db.execute(stmt)
        return res.scalar() or 0

    async def get_raw_enriched_tasks(self, status_filter, requester_id: Optional[int] = None) -> list:
        """
        ЯДРО ОПТИМИЗАЦИИ (Решение N+1):
        Абсолютно чистый и бесконфликтный сбор данных за 1 запрос к PostgreSQL.
        """
        # 1. Агрегирующий подзапрос стоимости остатков ТМЦ
        subq = (
            select(
                Stock.warehouse_id.label("wh_id"),
                func.sum(Stock.amount).label("total_qty"),
                func.sum(Stock.amount * 150.0).label("total_sum")
            )
            .group_by(Stock.warehouse_id)
            .subquery()
        )

        # 2. Основной каркас выборки (Вся цепочка joinedload переехала сюда из роутеров!)
        stmt = (
            select(WarehouseDeleteRequest)
            .options(
                joinedload(WarehouseDeleteRequest.requester),
                joinedload(WarehouseDeleteRequest.target_warehouse),
                joinedload(WarehouseDeleteRequest.warehouse)
                .selectinload(Warehouse.stocks)
                .joinedload(Stock.material)
            )
            .outerjoin(subq, WarehouseDeleteRequest.warehouse_id == subq.c.wh_id)
            .add_columns(
                subq.c.total_qty,
                subq.c.total_sum
            )
        )

        # 3. Безопасное наложение текстовых фильтров статуса
        if isinstance(status_filter, list):
            stmt = stmt.where(WarehouseDeleteRequest.status.in_(status_filter))
        else:
            stmt = stmt.where(WarehouseDeleteRequest.status == status_filter)

        # Если передан ID кладовщика, изолируем выборку для него
        if requester_id:
            stmt = stmt.where(WarehouseDeleteRequest.requester_id == requester_id)

        stmt = stmt.order_by(WarehouseDeleteRequest.created_at.desc())
        
        res = await self.db.execute(stmt)
        return res.all()