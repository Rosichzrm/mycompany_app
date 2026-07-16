# app\services\warehouse.py
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.material import MaterialRepository
from app.models.warehouse import Stock, MaterialTransaction, WarehouseDeleteRequest, Warehouse
from app.models.audit import AuditLog
from sqlalchemy import select, delete as sqlalchemy_delete

class WarehouseService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.material_repo = MaterialRepository(db)

    async def add_material_stock(self, material_id: int, warehouse_id: int, amount: float, transaction_type: str = "arrival") -> Stock:
        """
        Бизнес-логика оприходования (начисления) остатка ТМЦ на конкретный склад.
        Автоматически создает запись в журнале проводок ТМЦ.
        """
        if amount <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество должно быть больше нуля")

        try:
            # Пессимистично блокируем строку остатка для предотвращения Race Condition
            stock = await self.material_repo.get_stock_with_lock(material_id, warehouse_id)

            if stock:
                stock.amount += amount
            else:
                stock = Stock(material_id=material_id, warehouse_id=warehouse_id, amount=amount)
                self.material_repo.add_stock_entry(stock)
            
            # Логируем проводку в журнал ТМЦ
            transaction = MaterialTransaction(
                material_id=material_id,
                warehouse_id=warehouse_id,
                type=transaction_type,
                quantity=amount
            )
            self.material_repo.add_transaction_entry(transaction)
            
            await self.db.commit()
            return stock
        except Exception:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Ошибка при начислении ТМЦ на склад")

    async def create_material_with_initial_stock(self, obj_in_data: dict, warehouse_id: int = 1) -> any:
        """
        Бизнес-логика создания новой номенклатурной карточки и 
        автоматической инициализации её стартового остатка на складе.
        """
        quantity_to_add = obj_in_data.pop("quantity", 0.0)

        try:
            # Создаем саму номенклатуру (вызовется flush базового репозитория)
            new_material = await self.material_repo.create(obj_in_data)

            if quantity_to_add > 0:
                new_stock = Stock(
                    material_id=new_material.id,
                    warehouse_id=warehouse_id,
                    amount=quantity_to_add
                )
                self.material_repo.add_stock_entry(new_stock)
                
                transaction = MaterialTransaction(
                    material_id=new_material.id,
                    warehouse_id=warehouse_id,
                    type="arrival",
                    quantity=quantity_to_add
                )
                self.material_repo.add_transaction_entry(transaction)

            await self.db.commit()
            return new_material
        except Exception:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Ошибка при создании ТМЦ со стартовым остатком")

    async def transfer_material(self, material_id: int, from_wh_id: int, to_wh_id: int, amount: float):
        """
        Атомарный межскладской перевод ТМЦ, защищенный единым commit-блоком.
        Использует FOR UPDATE для исключения race condition при параллельных запросах.
        """
        if amount <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество должно быть больше нуля")
        if from_wh_id == to_wh_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Склады отправления и назначения совпадают")

        try:
            # 1. Проверяем и блокируем склад-донор
            stock_from = await self.material_repo.get_stock_with_lock(material_id, from_wh_id)
            if not stock_from or stock_from.amount < amount:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail=f"Недостаточно товара на складе (доступно: {stock_from.amount if stock_from else 0})"
                )

            # Списание со склада-донора
            stock_from.amount -= amount
            self.material_repo.add_transaction_entry(MaterialTransaction(
                material_id=material_id,
                warehouse_id=from_wh_id,
                type="transfer_out",
                quantity=amount
            ))

            # 2. Начисление на склад-получатель
            stock_to = await self.material_repo.get_stock_with_lock(material_id, to_wh_id)
            if stock_to:
                stock_to.amount += amount
            else:
                stock_to = Stock(material_id=material_id, warehouse_id=to_wh_id, amount=amount)
                self.material_repo.add_stock_entry(stock_to)

            self.material_repo.add_transaction_entry(MaterialTransaction(
                material_id=material_id,
                warehouse_id=to_wh_id,
                type="transfer_in",
                quantity=amount
            ))
                    
            await self.db.commit()
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception:
            await self.db.rollback()
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Ошибка СУБД при перемещении ТМЦ")

    async def remove_material_stock(self, material_id: int, warehouse_id: int, amount: float, actor_user, act_number: str, reason: str):
        """
        Бизнес-логика списания (расхода) материалов со склада по акту.
        Гарантирует одновременную фиксацию расхода ТМЦ и лога системного аудита.
        """
        if amount <= 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Количество должно быть больше нуля")

        try:
            # Блокируем строку остатка для предотвращения Race Condition
            stock = await self.material_repo.get_stock_with_lock(material_id, warehouse_id)
            if not stock or stock.amount < amount:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail=f"Недостаточно материалов для списания (доступно: {stock.amount if stock else 0})"
                )

            # Уменьшаем остаток ТМЦ
            stock.amount -= amount
            
            # Проводка в журнал материальных транзакций
            transaction = MaterialTransaction(
                material_id=material_id,
                warehouse_id=warehouse_id,
                type="write_off",
                quantity=amount,
                act_number=act_number,
                reason=reason
            )
            self.material_repo.add_transaction_entry(transaction)
            
            # Подготавливаем текстовое описание операции
            audit_details = f"Списание ТМЦ ID {material_id} со склада ID {warehouse_id} по акту {act_number}. Причина: {reason}. Количество: {amount}"
            
            # ФИКС: Передаем ФИО и Роль из объекта actor_user, чтобы удовлетворить NOT NULL ограничения базы данных
            audit = AuditLog(
                user_id=actor_user.id,
                operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
                operator_role=actor_user.role,  # Передаем роль сотрудника
                action="WRITE_OFF_MATERIAL",
                details=audit_details
            )
            self.db.add(audit)
            
            await self.db.commit()
            return stock
            
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception as e:
            await self.db.rollback()
            print(f"!!! КРИТИЧЕСКАЯ ОШИБКА СУБД ПРИ СПИСАНИИ ТМЦ: {str(e)} !!!")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail=f"Ошибка при проведении акта списания: {str(e)}"
            )

    async def process_warehouse_liquidation(self, request_id: int, actor_user) -> WarehouseDeleteRequest:
        """
        Комплексная бизнес-логика закрытия (ликвидации) склада.
        Автоматически распределяет проводки (ТОРГ-13/Списание), зачищает остатки и архивирует объект.
        """
        # 1. Загружаем заявку документооборота
        req_res = await self.db.execute(
            select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
        )
        del_request = req_res.scalar_one_or_none()
        if not del_request or del_request.status != "pending":
            raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

        # 2. Собираем текущие остатки ТМЦ на закрываемом складе
        stocks_res = await self.db.execute(
            select(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
        )
        active_stocks = stocks_res.scalars().all()

        # Вариант А: Накладная ТОРГ-13 (Внутреннее перемещение остатков)
        if del_request.document_type == "TORG_13":
            if not del_request.target_warehouse_id:
                raise HTTPException(status_code=400, detail="Не указан склад назначения для ТОРГ-13")
                
            for stock in active_stocks:
                if stock.amount > 0:
                    # Вызов адаптирован под ваши внутренние аргументы from_wh_id и to_wh_id
                    await self.transfer_material(
                        material_id=stock.material_id,
                        from_wh_id=del_request.warehouse_id,
                        to_wh_id=del_request.target_warehouse_id,
                        amount=stock.amount
                    )

        # Вариант Б: Акт на списание ТМЦ в ноль
        elif del_request.document_type == "ACT_WRITE_OFF":
            for stock in active_stocks:
                if stock.amount > 0:
                    await self.remove_material_stock(
                        material_id=stock.material_id,
                        warehouse_id=del_request.warehouse_id,
                        amount=stock.amount,
                        actor_id=del_request.requester_id,
                        act_number=f"АКТ-ЛИКВ-{request_id}",
                        reason=f"Ликвидация склада. Тип: {del_request.reason_type}"
                    )

        # Вариант В: DIRECT_DELETE (Склад пуст изначально)
        elif del_request.document_type == "DIRECT_DELETE":
            pass

        # 3. Полное удаление пустых/нулевых связующих строк остатков для закрываемого склада
        await self.db.execute(
            sqlalchemy_delete(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
        )
        
        # 4. Мягкое удаление: переводим физический склад в архивное состояние (is_active = False)
        wh_res = await self.db.execute(
            select(Warehouse).where(Warehouse.id == del_request.warehouse_id)
        )
        warehouse = wh_res.scalar_one_or_none()
        if warehouse:
            warehouse.is_active = False
            
        # 5. Пишем системный лог аудита безопасности предприятия
        log_entry = AuditLog(
            user_id=actor_user.id,
            operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
            operator_role=actor_user.role,
            action="Одобрение заявки на удаление склада",
            details=f"Утверждена ликвидация склада ID {del_request.warehouse_id}. Объект переведен в архив."
        )
        self.db.add(log_entry)

        # 6. Переводим статус заявки в финальный закрытый режим
        del_request.status = "approved"
        return del_request