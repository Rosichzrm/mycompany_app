from sqlalchemy import select, delete as sqlalchemy_delete
from fastapi import HTTPException, status
from app.models.warehouse import WarehouseDeleteRequest, Stock, Warehouse
from app.models.audit import AuditLog
from app.services.warehouse import WarehouseService  # Импортируем базовый сервис

class WarehouseWorkflowService:
    def __init__(self, db_session):
        self.db = db_session
        # Инициализируем базовый материальный сервис внутри документооборота
        self.wh_material_service = WarehouseService(db_session)

    async def process_warehouse_liquidation(self, request_id: int, actor_user) -> WarehouseDeleteRequest:
        """Проведение ликвидации склада: массовые проводки ТМЦ, зачистка остатков и архивация"""
        req_res = await self.db.execute(
            select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
        )
        del_request = req_res.scalar_one_or_none()
        if not del_request or del_request.status != "pending":
            raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

        stocks_res = await self.db.execute(
            select(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
        )
        active_stocks = stocks_res.scalars().all()

        # Вариант А: Массовое перемещение остатков по ТОРГ-13
        if del_request.document_type == "TORG_13":
            if not del_request.target_warehouse_id:
                raise HTTPException(status_code=400, detail="Не указан склад назначения для ТОРГ-13")
                
            for stock in active_stocks:
                if stock.amount > 0:
                    # Делегируем проводку базовому сервису
                    await self.wh_material_service.transfer_material(
                        material_id=stock.material_id,
                        from_wh_id=del_request.warehouse_id,
                        to_wh_id=del_request.target_warehouse_id,
                        amount=stock.amount
                    )

        # Вариант Б: Массовый акт списания ТМЦ в ноль
        elif del_request.document_type == "ACT_WRITE_OFF":
            for stock in active_stocks:
                if stock.amount > 0:
                    # Делегируем списание базовому сервису
                    await self.wh_material_service.remove_material_stock(
                        material_id=stock.material_id,
                        warehouse_id=del_request.warehouse_id,
                        amount=stock.amount,
                        actor_id=del_request.requester_id,
                        act_number=f"АКТ-ЛИКВ-{request_id}",
                        reason=f"Ликвидация склада. Тип: {del_request.reason_type}"
                    )

        # Зачистка связей пустых ячеек остатков
        await self.db.execute(
            sqlalchemy_delete(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
        )
        
        # Перевод физического склада в архив
        wh_res = await self.db.execute(
            select(Warehouse).where(Warehouse.id == del_request.warehouse_id)
        )
        warehouse = wh_res.scalar_one_or_none()
        if warehouse:
            warehouse.is_active = False
            
        # Логирование в аудит
        log_entry = AuditLog(
            user_id=actor_user.id,
            operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
            operator_role=actor_user.role,
            action="Одобрение заявки на удаление склада",
            details=f"Утверждена ликвидация склада ID {del_request.warehouse_id}. Объект переведен в архив."
        )
        self.db.add(log_entry)

        del_request.status = "approved"
        return del_request

    async def process_warehouse_restoration(self, request_id: int, actor_user) -> WarehouseDeleteRequest:
        """Проведение расконсервации: перевод склада обратно в эксплуатацию"""
        req_res = await self.db.execute(
            select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
        )
        restore_request = req_res.scalar_one_or_none()
        if not restore_request or restore_request.status != "pending":
            raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

        wh_res = await self.db.execute(
            select(Warehouse).where(Warehouse.id == restore_request.warehouse_id)
        )
        warehouse = wh_res.scalar_one_or_none()
        if not warehouse:
            raise HTTPException(status_code=404, detail="Объект склада не найден")

        # Аппаратное восстановление
        warehouse.is_active = True
        
        # Логирование операции в журнал
        log_entry = AuditLog(
            user_id=actor_user.id,
            operator_fio=f"{actor_user.last_name} {actor_user.first_name}",
            operator_role=actor_user.role,
            action="Одобрение расконсервации склада",
            details=f"Утверждено восстановление из архива склада «{warehouse.name}» (ID {warehouse.id})."
        )
        self.db.add(log_entry)

        restore_request.status = "approved"
        return restore_request