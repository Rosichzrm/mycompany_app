# app\repositories\warehouse_delete_request.py
from typing import Optional, Sequence
from sqlalchemy import select
from app.models import WarehouseDeleteRequest
from app.repositories.base import BaseRepository

class WarehouseDeleteRequestRepository(BaseRepository[WarehouseDeleteRequest]):
    model = WarehouseDeleteRequest  # Фиксируем модель запросов на удаление

    async def create_delete_request(self, warehouse_id: int, user_id: int, document_type: str, **kwargs) -> WarehouseDeleteRequest:
        """
        Создает запрос на удаление склада (WarehouseDeleteRequest).
        Используется flush(), чтобы сгенерировать ID запроса для модального окна HTMX.
        """
        # Интегрируем новые поля, которые мы добавили при рефакторинге модели warehouse.py
        request = WarehouseDeleteRequest(
            warehouse_id=warehouse_id,
            requester_id=user_id,  # Исправлено имя поля в соответствии с нашей моделью v2.0
            document_type=document_type,
            **kwargs
        )
        self.db.add(request)
        await self.db.flush()
        return request

    async def get_delete_request_by_id(self, request_id: int) -> Optional[WarehouseDeleteRequest]:
        """Получает объект запроса на удаление склада по его ID"""
        return await self.db.get(WarehouseDeleteRequest, request_id)

    async def get_all_active_delete_requests(self) -> Sequence[WarehouseDeleteRequest]:
        """Возвращает список всех открытых запросов на удаление складов"""
        stmt = select(WarehouseDeleteRequest).order_by(WarehouseDeleteRequest.id.desc())
        return (await self.db.scalars(stmt)).all()