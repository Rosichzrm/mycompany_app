# app\services\storage\warehouse.py
from typing import Any
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete as sqlalchemy_delete
from app.repositories import WarehouseRepository
from app.services.storage.material_stock import MaterialStockService
from app.models import Warehouse, WarehouseDeleteRequest, Stock, AuditLog

class WarehouseService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.warehouse_repo = WarehouseRepository(db)
        # Внедряем смежный доменный сервис материального учета для пакетных проводок
        self.material_stock_service = MaterialStockService(db)

    async def process_warehouse_liquidation(self, request_id: int, actor_user: Any) -> WarehouseDeleteRequest:
        """
        Комплексная бизнес-логика закрытия (ликвидации) склада.
        Автоматически распределяет проводки, зачищает остатки и архивирует объект.
        """
        # ОПТИМИЗАЦИЯ v2.0: Проверяем локальную память сессии через db.get() во избежание N+1
        del_request = await self.db.get(WarehouseDeleteRequest, request_id)
        if not del_request or del_request.status != "pending":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заявка не найдена или уже обработана")

        # Собираем текущие остатки ТМЦ на закрываемом складе через db.scalars()
        stocks_stmt = select(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
        active_stocks = (await self.db.scalars(stocks_stmt)).all()

        try:
            # Вариант А: Накладная ТОРГ-13 (Внутреннее перемещение остатков)
            if del_request.document_type == "TORG_13":
                if not del_request.target_warehouse_id:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Не указан склад назначения для ТОРГ-13")

                for stock in active_stocks:
                    if stock.amount > 0:
                        await self.material_stock_service.transfer_material(
                            material_id=stock.material_id,
                            from_wh_id=del_request.warehouse_id,
                            to_wh_id=del_request.target_warehouse_id,
                            amount=stock.amount
                        )

            # Вариант Б: Акт на списание ТМЦ в ноль
            elif del_request.document_type == "ACT_WRITE_OFF":
                for stock in active_stocks:
                    if stock.amount > 0:
                        await self.material_stock_service.remove_material_stock(
                            material_id=stock.material_id,
                            warehouse_id=del_request.warehouse_id,
                            amount=stock.amount,
                            actor_user=actor_user,
                            act_number=f"АКТ-ЛИКВ-{request_id}",
                            reason=f"Ликвидация склада. Тип: {del_request.reason_type}"
                        )

            # Вариант В: DIRECT_DELETE (Склад пуст изначально)
            elif del_request.document_type == "DIRECT_DELETE":
                pass

            # Полное удаление пустых/нулевых связующих строк остатков для закрываемого склада
            delete_stocks_stmt = sqlalchemy_delete(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
            await self.db.execute(delete_stocks_stmt)

            # Мягкое удаление: переводим физический склад в архивное состояние
            warehouse = await self.db.get(Warehouse, del_request.warehouse_id)
            if warehouse:
                warehouse.is_active = False

            # Пишем системный лог аудита безопасности предприятия
            role_str = actor_user.role.value if hasattr(actor_user.role, 'value') else str(actor_user.role)
            log_entry = AuditLog(
                user_id=actor_user.id,
                operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
                operator_role=role_str,
                action="Одобрение заявки на удаление склада",
                details=f"Утверждена ликвидация склада ID {del_request.warehouse_id}. Объект переведен в архив."
            )
            self.db.add(log_entry)

            # Переводим статус заявки в финальный закрытый режим
            del_request.status = "approved"
            
            await self.db.commit()
            return del_request

        except Exception:
            await self.db.rollback()
            raise

    async def process_warehouse_restoration(self, request_id: int, actor_user: Any) -> WarehouseDeleteRequest:
        """Проведение расконсервации: перевод склада обратно в эксплуатацию из архивного состояния."""
        # ОПТИМИЗАЦИЯ v2.0: db.get() мгновенно проверяет память сессии
        restore_request = await self.db.get(WarehouseDeleteRequest, request_id)
        if not restore_request or restore_request.status != "pending":
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заявка не найдена или уже обработана")

        warehouse = await self.db.get(Warehouse, restore_request.warehouse_id)
        if not warehouse:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Объект склада не найден")

        try:
            # Аппаратное восстановление флага эксплуатации
            warehouse.is_active = True

            # Логирование операции в системный журнал аудита
            role_str = actor_user.role.value if hasattr(actor_user.role, 'value') else str(actor_user.role)
            log_entry = AuditLog(
                user_id=actor_user.id,
                operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
                operator_role=role_str,
                action="Одобрение расконсервации склада",
                details=f"Утверждено восстановление из архива склада «{warehouse.name}» (ID {warehouse.id})."
            )
            self.db.add(log_entry)

            # Переводим статус заявки в финальный закрытый режим
            restore_request.status = "approved"
            
            await self.db.commit()
            return restore_request
            
        except Exception:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Ошибка СУБД при расконсервации склада"
            )