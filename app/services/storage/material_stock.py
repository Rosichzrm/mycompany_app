# app\services\storage\material_stock.py
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories import MaterialRepository
from app.models import Stock, MaterialTransaction, AuditLog

class MaterialStockService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.material_repo = MaterialRepository(db)

    async def add_material_stock(self, material_id: int, warehouse_id: int, amount: float, transaction_type: str = "arrival") -> Stock:
        """Бизнес-логика оприходования (начисления) остатка ТМЦ на конкретный склад с записью в журнал проводок ТМЦ."""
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

    async def create_material_with_initial_stock(self, obj_in_data: dict[str, Any], warehouse_id: int = 1) -> Any:
        """Бизнес-логика создания новой номенклатурной карточки и автоматической инициализации её стартового остатка."""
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

    async def transfer_material(self, material_id: int, from_wh_id: int, to_wh_id: int, amount: float) -> None:
        """Атомарный межскладской перевод ТМЦ, защищенный единым commit-блоком."""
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

    async def remove_material_stock(self, material_id: int, warehouse_id: int, amount: float, actor_user: Any, act_number: str, reason: str) -> Stock:
        """Бизнес-логика списания материалов со склада по акту."""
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

            # Роль извлекается в виде строки (.value или .name) во избежание конфликтов NOT NULL ограничений базы данных
            role_str = actor_user.role.value if hasattr(actor_user.role, 'value') else str(actor_user.role)
            audit = AuditLog(
                user_id=actor_user.id,
                operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
                operator_role=role_str,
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
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Ошибка при проведении акта списания: {str(e)}")