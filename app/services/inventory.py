from datetime import datetime, timezone
from typing import List, Dict
from fastapi import HTTPException, status
from app.repositories.inventory import InventoryRepository
from app.models.inventory import InventorySession, InventoryItem
from app.models.warehouse import Stock, MaterialTransaction
from app.models.audit import AuditLog
from sqlalchemy.ext.asyncio import AsyncSession

class InventoryService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.inventory_repo = InventoryRepository(db)

    async def create_inventory_session(self, warehouse_id: int, creator_id: int, commission_ids: List[int]) -> InventorySession:
        """
        Бизнес-логика открытия инвентаризации.
        Создает сессию, делает снимок остатков ('Книга') и привязывает комиссию.
        """
        now_time = datetime.now(timezone.utc).replace(tzinfo=None)
        
        try:
            # 1. Создаем саму сессию инвентаризации
            session_data = {
                "warehouse_id": warehouse_id,
                "status": "draft",
                "created_by_id": creator_id,
                "created_at": now_time,
                "updated_at": now_time
            }
            session = await self.inventory_repo.create(session_data)
            
            # 2. Берем текущие остатки со склада для снимка "Книги"
            stocks = await self.inventory_repo.get_warehouse_stocks(warehouse_id)
            
            # 3. Наполняем ведомость позициями
            for stock in stocks:
                item = InventoryItem(
                    session_id=session.id,
                    material_id=stock.material_id,
                    book_amount=stock.amount,
                    fact_amount=stock.amount  # По умолчанию факт равен книге
                )
                self.inventory_repo.add_entry(item)
                
            # 4. Привязываем членов комиссии
            for emp_id in commission_ids:
                await self.inventory_repo.link_commission_member(session.id, emp_id)
                
            await self.db.commit()
            
            # Возвращаем сессию с полной предзагрузкой связей во избежание MissingGreenlet
            return await self.inventory_repo.get_session_with_relations(session.id)
            
        except Exception:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Ошибка при создании сессии инвентаризации"
            )

    async def sign_inventory_document(self, session_id: int, employee_id: int) -> bool:
        """
        Бизнес-логика подписания документа членом комиссии.
        """
        session = await self.inventory_repo.get_by_id(session_id)
        if not session:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия инвентаризации не найдена")
        if session.status == "completed":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Нельзя подписать уже проведенную инвентаризацию")

        try:
            now_time = datetime.now(timezone.utc).replace(tzinfo=None)
            success = await self.inventory_repo.update_commission_signature(session_id, employee_id, now_time)
            
            if not success:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Сотрудник не входит в состав комиссии")
                
            await self.db.commit()
            return True
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Ошибка при подписании документа")

    async def complete_and_apply_inventory(self, session_id: int, actor_id: int):
        """
        Бизнес-логика проведения инвентаризации.
        Проверяет подписи, рассчитывает излишки/недостачи и корректирует баланс склада.
        """
        try:
            # Блокируем сессию от параллельного проведения (Race Condition)
            session = await self.inventory_repo.get_session_with_lock(session_id)
            if not session:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сессия не найдена")
            if session.status == "completed":
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Инвентаризация уже проведена")
                
            # Проверяем, все ли члены комиссии подписали документ
            unsigned_members = await self.inventory_repo.get_unsigned_commission_members(session_id)
            if unsigned_members:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail="Документ не может быть проведен: собраны не все подписи комиссии"
                )

            # Получаем все позиции ведомости для сверки Книга/Факт
            items = await self.inventory_repo.get_session_items(session_id)

            for item in items:
                # В вашей модели это factual_quantity и accounting_quantity (из Pydantic-схем)
                # или fact_amount / book_amount из исходного кода. Используем ваши имена:
                fact = item.factual_quantity if hasattr(item, 'factual_quantity') else item.fact_amount
                book = item.accounting_quantity if hasattr(item, 'accounting_quantity') else item.book_amount
                
                diff = fact - book
                if diff == 0:
                    continue
                    
                # Блокируем строку остатка на складе (FOR UPDATE)
                stock = await self.inventory_repo.get_stock_with_lock(session.warehouse_id, item.material_id)

                if diff > 0:  # ИЗЛИШЕК (Приходуем)
                    if not stock:
                        stock = Stock(warehouse_id=session.warehouse_id, material_id=item.material_id, amount=0)
                        self.inventory_repo.add_entry(stock)
                    stock.amount += diff
                    
                    self.inventory_repo.add_entry(MaterialTransaction(
                        material_id=item.material_id,
                        warehouse_id=session.warehouse_id,
                        type="arrival", 
                        quantity=diff,
                        reason=f"Инвентаризация сессия №{session_id} (Излишек)"
                    ))
                    
                elif diff < 0:  # НЕДОСТАЧА (Списываем)
                    abs_diff = abs(diff)
                    if not stock or stock.amount < abs_diff:
                        raise HTTPException(
                            status_code=status.HTTP_400_BAD_REQUEST, 
                            detail=f"Ошибка проведения недостачи: на складе недостаточно остатка для списания ID:{item.material_id}"
                        )
                        
                    stock.amount -= abs_diff
                    self.inventory_repo.add_entry(MaterialTransaction(
                        material_id=item.material_id,
                        warehouse_id=session.warehouse_id,
                        type="write_off",
                        quantity=abs_diff,
                        reason=f"Инвентаризация сессия №{session_id} (Недостача)"
                    ))

            # Переводим статус сессии в "Проведена"
            session.status = "completed"
            session.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
            
            # Фиксируем действие в глобальном аудит-логе
            self.inventory_repo.add_entry(AuditLog(
                user_id=actor_id,
                action="INVENTORY_COMPLETED",
                payload={"session_id": session_id, "warehouse_id": session.warehouse_id}
            ))
            
            await self.db.commit()
            
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Ошибка при проведении результатов инвентаризации")