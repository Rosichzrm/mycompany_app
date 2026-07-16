# app\repositories\warehouse.py
from typing import List, Optional
from sqlalchemy import select
from app.models.warehouse import Warehouse, WarehouseDeleteRequest
from .base import BaseRepository

class WarehouseRepository(BaseRepository[Warehouse]):
    model = Warehouse  # Фиксируем модель для базового класса

    async def create_delete_request(self, warehouse_id: int, user_id: int) -> WarehouseDeleteRequest:
        """
        Создает запрос на удаление склада (WarehouseDeleteRequest).
        Используется flush(), чтобы сгенерировать ID запроса для модального окна HTMX.
        """
        request = WarehouseDeleteRequest(
            warehouse_id=warehouse_id,
            requested_by_id=user_id
        )
        self.db.add(request)
        await self.db.flush()
        return request

    async def get_delete_request_by_id(self, request_id: int) -> Optional[WarehouseDeleteRequest]:
        """Получает объект запроса на удаление склада по его ID"""
        stmt = select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_active_delete_requests(self) -> List[WarehouseDeleteRequest]:
        """Возвращает список всех открытых запросов на удаление складов"""
        stmt = select(WarehouseDeleteRequest)
        result = await self.db.execute(stmt)
        return result.scalars().all()