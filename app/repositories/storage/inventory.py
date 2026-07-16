# app\repositories\inventory.py
from typing import List, Optional, Sequence, Any
from sqlalchemy import select, update, insert
from sqlalchemy.orm import selectinload
from app.models import InventorySession, InventoryItem, inventory_commission, Stock
from app.repositories.base import BaseRepository

class InventoryRepository(BaseRepository[InventorySession]):
    model = InventorySession  # Фиксируем модель для базового класса

    async def get_session_with_lock(self, session_id: int) -> Optional[InventorySession]:
        """Получение сессии с пессимистичной блокировкой строки (FOR UPDATE)"""
        stmt = (
            select(InventorySession)
            .where(InventorySession.id == session_id)
            .with_for_update()
        )
        return await self.db.scalar(stmt)

    async def get_session_with_relations(self, session_id: int) -> Optional[InventorySession]:
        """Получение сессии с предзагрузкой позиций и комиссии для исключения MissingGreenlet"""
        stmt = (
            select(InventorySession)
            .where(InventorySession.id == session_id)
            .options(
                selectinload(InventorySession.items),
                # Если в модели Employee/InventorySession связь названа комиссией, 
                # selectinload отработает идеально.
                selectinload(InventorySession.inventory_sessions)  
            )
        )
        return await self.db.scalar(stmt)

    async def get_warehouse_stocks(self, warehouse_id: int) -> Sequence[Stock]:
        """Получение всех остатков склада для снимка Книги"""
        stmt = select(Stock).where(Stock.warehouse_id == warehouse_id)
        return (await self.db.scalars(stmt)).all()

    async def get_unsigned_commission_members(self, session_id: int) -> Sequence[Any]:
        """Проверка наличия неподписавших членов комиссии"""
        stmt = (
            select(inventory_commission)
            .where(
                inventory_commission.c.session_id == session_id,
                inventory_commission.c.is_signed == False
            )
        )
        # КРИТИЧЕСКИЙ ФИКС: Для сырых таблиц Table (без Mapped) метод scalars() 
        # возвращает только первый элемент строки (session_id). 
        # Чтобы прочитать всю строку данных, используем execute() + .all()
        result = await self.db.execute(stmt)
        return result.all()

    async def get_session_items(self, session_id: int) -> Sequence[InventoryItem]:
        """Получение всех позиций ведомости для расчета излишков/недостач"""
        stmt = select(InventoryItem).where(InventoryItem.session_id == session_id)
        return (await self.db.scalars(stmt)).all()

    async def get_stock_with_lock(self, warehouse_id: int, material_id: int) -> Optional[Stock]:
        """Блокировка и получение строки остатка товара на складе (FOR UPDATE)"""
        stmt = (
            select(Stock)
            .where(
                Stock.warehouse_id == warehouse_id, 
                Stock.material_id == material_id
            )
            .with_for_update()
        )
        return await self.db.scalar(stmt)

    def add_entry(self, obj: Any) -> None:
        """Добавление любого объекта (Item, Transaction, Audit) в сессию СУБД"""
        self.db.add(obj)

    async def link_commission_member(self, session_id: int, employee_id: int) -> None:
        """Запись члена комиссии в промежуточную таблицу через insert-выражение"""
        # СТРОГИЙ ФИКС СИНТАКСИСА v2.0: вместо Table.insert() используем функцию insert(Table)
        stmt = (
            insert(inventory_commission)
            .values(
                session_id=session_id,
                employee_id=employee_id,
                is_signed=False
            )
        )
        await self.db.execute(stmt)

    async def update_items_factual_quantity(self, session_id: int, items_fact: dict[int, float]) -> None:
        """Пакетное обновление фактического количества кладовщиком"""
        for mat_id, fact in items_fact.items():
            stmt = (
                update(InventoryItem)
                .where(
                    InventoryItem.session_id == session_id, 
                    InventoryItem.material_id == mat_id
                )
                .values(fact_amount=fact)
            )
            await self.db.execute(stmt)
        # Однократный flush после завершения всего цикла обновлений гораздо производительнее
        await self.db.flush()

    async def update_commission_signature(self, session_id: int, employee_id: int, signed_at_time: Any) -> bool:
        """Обновление флага подписи члена комиссии"""
        stmt = (
            update(inventory_commission)
            .where(
                inventory_commission.c.session_id == session_id,
                inventory_commission.c.employee_id == employee_id
            )
            .values(
                is_signed=True,
                signed_at=signed_at_time
            )
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return result.rowcount > 0