# app\repositories\user.py
from typing import Optional, Sequence, Any
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.models import Employee, UserRole
from app.repositories.base import BaseRepository

class UserRepository(BaseRepository[Employee]):
    model = Employee  # Фиксируем модель для базового класса

    async def get_by_username(self, username: str) -> Optional[Employee]:
        """Поиск сотрудника по имени пользователя (для авторизации)"""
        stmt = select(Employee).where(Employee.username == username)
        return await self.db.scalar(stmt)

    async def get_by_id(self, user_id: int) -> Optional[Employee]:
        """Поиск сотрудника по ID с жадной загрузкой его департамента"""
        stmt = (
            select(Employee)
            .where(Employee.id == user_id)
            .options(selectinload(Employee.department))
        )
        return await self.db.scalar(stmt)

    async def get_all_employees_with_departments(self) -> Sequence[Employee]:
        """Получение списка всех сотрудников вместе с их департаментами для таблицы админа"""
        stmt = select(Employee).options(selectinload(Employee.department))
        return (await self.db.scalars(stmt)).all()

    async def create_employee(self, data: dict[str, Any]) -> Employee:
        """Создание сотрудника в рамках транзакции сервиса (через flush)"""
        new_employee = Employee(**data)
        self.db.add(new_employee)
        await self.db.flush()  # Генерирует ID, но оставляет транзакцию открытой
        return new_employee
        
    async def count_super_admins(self) -> int:
        """Подсчет количества активных супер-администраторов для проверки лимитов"""
        stmt = (
            select(func.count())
            .select_from(Employee)
            .where(Employee.role == UserRole.SUPER_ADMIN)
        )
        return await self.db.scalar(stmt) or 0