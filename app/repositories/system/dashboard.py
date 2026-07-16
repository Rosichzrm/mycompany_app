# app\repositories\dashboard.py
from typing import Any, Optional, Sequence
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, and_
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.dialects.postgresql import JSONB

# Импортируем все модели из единого пакета после реструктуризации папок
from app.models import (
    DashboardWidget,
    InventoryOrder,
    InventorySession,
    WarehouseDeleteRequest,
    Stock,
    Warehouse,
    DocumentWorkflowStep,
    Document
)

class DashboardRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_active_widgets(self) -> Sequence[DashboardWidget]:
        """Извлекает все активные виджеты из БД"""
        stmt = select(DashboardWidget).where(DashboardWidget.is_active == True)
        return (await self.db.scalars(stmt)).all()

    async def get_user_inventory_orders(self, user_id: int) -> Sequence[InventoryOrder]:
        """Ищет активные приказы инвентаризации через типизированный JSONB оператор contains."""
        stmt = (
            select(InventoryOrder)
            .where(InventoryOrder.is_active == True)
            .where(
                (InventoryOrder.chairman_id == user_id) |
                (InventoryOrder.commission_members.cast(JSONB).contains([user_id]))
            )
        )
        return (await self.db.scalars(stmt)).all()

    async def get_active_inventories_count(self) -> int:
        """Считает количество ведомостей в статусе active"""
        stmt = select(func.count(InventorySession.id)).where(InventorySession.status == "active")
        return await self.db.scalar(stmt) or 0

    async def get_raw_enriched_tasks(self, status_filter: str | list[str], requester_id: Optional[int] = None) -> Sequence[Any]:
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

        # 2. Основной каркас выборки (Сложная цепочка связей)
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

        # Так как метод add_columns возвращает кортежи (строки СУБД + сущность), 
        # здесь мы ОБЯЗАТЕЛЬНО используем execute(), а не scalars()
        res = await self.db.execute(stmt)
        return res.all()

    async def get_all_widgets_sorted(self) -> Sequence[DashboardWidget]:
        """Получает все виджеты панели, отсортированные по порядку."""
        stmt = select(DashboardWidget).order_by(DashboardWidget.sort_order.asc())
        return (await self.db.scalars(stmt)).all()

    async def get_widget_by_key(self, widget_key: str) -> Optional[DashboardWidget]:
        """Ищет конкретный виджет в БД по его уникальному ключу."""
        stmt = select(DashboardWidget).where(DashboardWidget.widget_key == widget_key)
        return await self.db.scalar(stmt)

    async def update_widget_placement(self, widget: DashboardWidget, placement: dict[str, Any]) -> None:
        """Записывает обновленный JSON-маппинг в объект модели и выполняет flush."""
        widget.placement = placement
        # Убран commit(). Управление транзакцией должно быть на уровне сервиса/роутера.
        await self.db.flush()

    async def get_pending_workflow_steps_count(self, user_id: int, role_value: str) -> int:
        """Считает количество документов, ожидающих согласования текущим пользователем/ролью."""
        # В v2.0 явный метод join() внутри select_from пишется проще без оберток
        stmt = (
            select(func.count(DocumentWorkflowStep.id))
            .select_from(DocumentWorkflowStep)
            .join(Document, Document.id == DocumentWorkflowStep.document_id)
            .where(Document.status == "ON_APPROVAL")
            .where(DocumentWorkflowStep.status == "ACTIVE")
            .where(
                (DocumentWorkflowStep.assigned_user_id == user_id) |
                (DocumentWorkflowStep.assigned_role == role_value) |
                (DocumentWorkflowStep.assigned_role == f"UserRole.{role_value}")
            )
        )
        return await self.db.scalar(stmt) or 0