# app\repositories\department.py
from typing import Sequence
from sqlalchemy import select
from app.models import Department
from app.repositories.base import BaseRepository

class DepartmentRepository(BaseRepository[Department]):
    model = Department  # Фиксируем модель справочника подразделений

    async def get_all_departments(self) -> Sequence[Department]:
        """Получение списка всех департаментов системы"""
        stmt = select(Department).order_by(Department.name.asc())
        return (await self.db.scalars(stmt)).all()