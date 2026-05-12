from sqlalchemy import select, func
from app.models.company import Employee, UserRole
from .base import BaseRepository

class UserRepository(BaseRepository):
    async def get_by_username(self, username: str) -> Employee | None:
        """Поиск сотрудника по логину для авторизации"""
        result = await self.db.execute(
            select(Employee).where(Employee.username == username)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> Employee | None:
        """Получение данных сотрудника по ID (для проверки токена)"""
        return await self.db.get(Employee, user_id)

    async def create_employee(self, data: dict) -> Employee:
        """Создание нового сотрудника"""
        new_employee = Employee(**data)
        self.db.add(new_employee)
        await self.db.commit()
        await self.db.refresh(new_employee)
        return new_employee
        
    async def count_super_admins(self) -> int:
        result = await self.db.execute(
            select(func.count()).select_from(Employee).where(Employee.role == UserRole.SUPER_ADMIN)
        )
        return result.scalar() or 0