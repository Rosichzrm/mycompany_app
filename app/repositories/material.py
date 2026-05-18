from __future__ import annotations
from typing import List, Optional
from sqlalchemy import select, or_, delete as sqlalchemy_delete
from sqlalchemy.orm import selectinload
from app.repositories.base import BaseRepository
from app.models.warehouse import Material, Stock, Warehouse, MaterialTransaction

class MaterialRepository(BaseRepository[Material]):
    model = Material  # ФИКС: Декларативная привязка модели для базового класса

    async def get_all(self) -> List[Material]:
        """Возвращает все материалы с предзагрузкой остатков и складов для исключения MissingGreenlet"""
        stmt = (
            select(self.model)
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse)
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
                selectinload(self.model.stocks).selectinload(Stock.warehouse)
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
                selectinload(self.model.stocks).selectinload(Stock.warehouse)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
       
    async def add_stock(self, material_id: int, warehouse_id: int, amount: float, auto_commit: bool = True):
        """
        Внутренний метод начисления остатка ТМЦ на склад.
        Параметр auto_commit позволяет объединять вызов в единую атомарную транзакцию.
        """
        stmt = select(Stock).where(
            Stock.material_id == material_id, 
            Stock.warehouse_id == warehouse_id
        )
        result = await self.db.execute(stmt)
        stock = result.scalar_one_or_none()

        if stock:
            stock.amount += amount
        else:
            stock = Stock(material_id=material_id, warehouse_id=warehouse_id, amount=amount)
            self.db.add(stock)
        
        transaction = MaterialTransaction(
            material_id=material_id,
            type="arrival",
            quantity=amount
        )
        self.db.add(transaction)
        
        if auto_commit:
            await self.db.commit()
    
    async def create_with_stock(self, obj_in_data: dict, warehouse_id: int = 1) -> Material:
        """Создает новый номенклатурный номер и сразу инициализирует его стартовый остаток"""
        quantity_to_add = obj_in_data.pop("quantity", 0.0)

        new_material = self.model(**obj_in_data)
        self.db.add(new_material)

        # Выделяем ID без фиксации транзакции (генерация SEQUENCE в PostgreSQL)
        await self.db.flush() 

        new_stock = Stock(
            material_id=new_material.id,
            warehouse_id=warehouse_id,
            amount=quantity_to_add
        )
        self.db.add(new_stock)

        await self.db.commit()
        await self.db.refresh(new_material)
        return new_material 
        
    async def delete(self, id: int) -> bool:
        """
        Каскадное удаление карточки материала. 
        Внимание: для сохранения финансового аудита рекомендуется в будущем заменить на флаг is_deleted
        """
        await self.db.execute(sqlalchemy_delete(Stock).where(Stock.material_id == id))
        await self.db.execute(sqlalchemy_delete(MaterialTransaction).where(MaterialTransaction.material_id == id))
        
        stmt = sqlalchemy_delete(self.model).where(self.model.id == id)
        result = await self.db.execute(stmt)
        
        await self.db.commit()
        return result.rowcount > 0        
        
    async def transfer_stock(self, material_id: int, from_wh_id: int, to_wh_id: int, amount: float):
        """Атомарный межскладской перевод ТМЦ защищенный единым commit-блоком"""
        stmt_from = select(Stock).where(
            Stock.material_id == material_id, 
            Stock.warehouse_id == from_wh_id
        )
        res_from = await self.db.execute(stmt_from)
        stock_from = res_from.scalar_one_or_none()

        if not stock_from or stock_from.amount < amount:
            raise ValueError(f"Недостаточно товара на складе (доступно: {stock_from.amount if stock_from else 0})")

        # 1. Списание со склада-донора
        stock_from.amount -= amount

        # 2. Начисление на склад-получатель БЕЗ промежуточного коммита (auto_commit=False)
        await self.add_stock(material_id, to_wh_id, amount, auto_commit=False)
        
        # 3. Логирование операции расхода для первого склада
        departure_trans = MaterialTransaction(
            material_id=material_id,
            type="transfer_out",
            quantity=amount
        )
        self.db.add(departure_trans)

        # 4. ФИКС: Единая точка фиксации всей цепочки изменений в СУБД
        await self.db.commit()

    async def remove_stock(self, material_id: int, warehouse_id: int, amount: float):
        """Списание (расход) материалов со склада"""
        stmt = select(Stock).where(
            Stock.material_id == material_id, 
            Stock.warehouse_id == warehouse_id
        )
        result = await self.db.execute(stmt)
        stock = result.scalar_one_or_none()

        if not stock or stock.amount < amount:
            raise ValueError(f"Недостаточно материалов для списания (доступно: {stock.amount if stock else 0})")

        # Уменьшаем остаток
        stock.amount -= amount
        
        # Логируем транзакцию расхода (строго "departure")
        transaction = MaterialTransaction(
            material_id=material_id,
            type="departure",
            quantity=amount
        )
        self.db.add(transaction)
        await self.db.commit()