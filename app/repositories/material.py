from __future__ import annotations
from typing import List, Optional
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.repositories.base import BaseRepository
from app.models.warehouse import Material, Stock, MaterialTransaction

class MaterialRepository(BaseRepository[Material]):
    model = Material  # Привязка модели для базового класса

    async def get_all(self) -> List[Material]:
        """Возвращает все материалы с предзагрузкой остатков и складов для исключения MissingGreenlet"""
        stmt = (
            select(self.model)
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse),
                selectinload(self.model.transactions)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
        
    async def get_by_id(self, id: int) -> Optional[Material]:
        """Получает материал по ID с полной картой остатков для форм перемещения/пополнения ТМЦ"""
        stmt = (
            select(self.model)
            .where(self.model.id == id)
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse),
                selectinload(self.model.transactions)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def search(self, query: str) -> List[Material]:
        """Поиск материалов 'на лету' по текстовому совпадению с ilike"""
        if not query:
            return await self.get_all()
        
        stmt = (
            select(self.model)
            .where(self.model.name.ilike(f"%{query}%"))
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse),
                selectinload(self.model.transactions)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def get_stock_with_lock(self, material_id: int, warehouse_id: int) -> Optional[Stock]:
        """Получение строки остатка с пессимистичной блокировкой строки (FOR UPDATE)"""
        stmt = (
            select(Stock)
            .where(Stock.material_id == material_id, Stock.warehouse_id == warehouse_id)
            .with_for_update()
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    def add_stock_entry(self, stock: Stock) -> None:
        """Добавление нового объекта остатка в сессию (без flush/commit)"""
        self.db.add(stock)

    def add_transaction_entry(self, transaction: MaterialTransaction) -> None:
        """Добавление записи о транзакции ТМЦ в сессию (без flush/commit)"""
        self.db.add(transaction)

    def add_audit_entry(self, audit_log_obj) -> None:
        """Добавление записи аудита в сессию (динамический тип, чтобы не зависеть от импорта модели)"""
        self.db.add(audit_log_obj)

    async def delete(self, id: int) -> bool:
        """Каскадное удаление карточки материала через flush"""
        obj = await self.get_by_id(id)
        if obj:
            await self.db.delete(obj)
            await self.db.flush()
            return True
        return False