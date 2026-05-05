from __future__ import annotations
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload  # Важно для асинхронной загрузки связей
from app.repositories.base import BaseRepository
from app.models.warehouse import Material, Stock, Warehouse, MaterialTransaction
from sqlalchemy.ext.asyncio import AsyncSession

class MaterialRepository(BaseRepository[Material]):
    def __init__(self, db: AsyncSession):
        super().__init__(model=Material, db=db)
        
    async def get_all(self):
        """Переопределяем get_all, чтобы сразу подгружать склады"""
        stmt = (
            select(self.model)
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
    
    # Можно добавить специфичный метод, например, поиск материалов, которые заканчиваются
    #def get_low_stock(self):
        #return self.db.query(self.model).filter(self.model.quantity <= self.model.min_stock).all()
        
    async def get_by_id(self, id: int):
        """Переопределяем для формы перемещения"""
        stmt = (
            select(self.model)
            .where(self.model.id == id)
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def search(self, query: str):
        if not query:
            return await self.get_all()
        
        stmt = (
            select(self.model)
            .where(
                or_(
                    self.model.name.ilike(f"%{query}%")
                )
            )
            .options(
                selectinload(self.model.stocks).selectinload(Stock.warehouse)
            )
        )
        result = await self.db.execute(stmt)
        return result.scalars().all()
       
    async def add_stock(self, material_id: int, warehouse_id: int, amount: float):
        # 1. Ищем, есть ли уже этот материал на этом складе
        stmt = select(Stock).where(
            Stock.material_id == material_id, 
            Stock.warehouse_id == warehouse_id
        )
        result = await self.db.execute(stmt)
        stock = result.scalar_one_or_none()

        if stock:
            stock.amount += amount
        else:
            # Если нет — создаем новую запись
            stock = Stock(material_id=material_id, warehouse_id=warehouse_id, amount=amount)
            self.db.add(stock)
        
        # 2. Логируем транзакцию
        transaction = MaterialTransaction(
            material_id=material_id,
            type="arrival",
            quantity=amount
        )
        self.db.add(transaction)
        
        await self.db.commit()
    
    async def create_with_stock(self, obj_in_data: dict, warehouse_id: int = 1):
        # Извлекаем количество, чтобы оно не ушло в таблицу Material (там теперь этого поля нет)
        quantity_to_add = obj_in_data.pop("quantity", 0.0)

        # 1. Создаем сам материал
        new_material = self.model(**obj_in_data)
        self.db.add(new_material)

        # Flush позволяет получить ID нового материала, не закрывая транзакцию
        await self.db.flush() 

        # 2. Создаем запись остатка на складе
        new_stock = Stock(
            material_id=new_material.id,
            warehouse_id=warehouse_id,
            amount=quantity_to_add
        )
        self.db.add(new_stock)

        # 3. Фиксируем всё в базе
        await self.db.commit()
        await self.db.refresh(new_material)
        return new_material 
        
    async def delete(self, id: int) -> bool:
        from sqlalchemy import delete as sqlalchemy_delete
        
        # 1. Удаляем все связанные данные из дочерних таблиц
        # Сначала остатки на складах
        await self.db.execute(sqlalchemy_delete(Stock).where(Stock.material_id == id))
        # Затем историю транзакций
        await self.db.execute(sqlalchemy_delete(MaterialTransaction).where(MaterialTransaction.material_id == id))
        
        # 2. Теперь удаляем сам материал из основной таблицы
        stmt = sqlalchemy_delete(self.model).where(self.model.id == id)
        result = await self.db.execute(stmt)
        
        await self.db.commit()
        return result.rowcount > 0        
        
        
    async def transfer_stock(self, material_id: int, from_wh_id: int, to_wh_id: int, amount: float):
        # 1. Ищем запись "Откуда"
        stmt_from = select(Stock).where(
            Stock.material_id == material_id, 
            Stock.warehouse_id == from_wh_id
        )
        res_from = await self.db.execute(stmt_from)
        stock_from = res_from.scalar_one_or_none()

        if not stock_from or stock_from.amount < amount:
            raise ValueError(f"Недостаточно товара на складе (доступно: {stock_from.amount if stock_from else 0})")

        # 2. Уменьшаем остаток
        stock_from.amount -= amount

        # 3. Увеличиваем остаток "Куда" (используем наш готовый метод add_stock)
        await self.add_stock(material_id, to_wh_id, amount)
        
        # 4. Логируем перемещение (add_stock создаст запись arrival, 
        # можно добавить еще одну для списания с первого склада)
        departure_trans = MaterialTransaction(
            material_id=material_id,
            type="transfer_out",
            quantity=amount
        )
        self.db.add(departure_trans)

        await self.db.commit()

        