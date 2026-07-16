# app\repositories\user.py
from typing import List, Optional
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.models.company import Employee, UserRole, Department
from .base import BaseRepository

class UserRepository(BaseRepository[Employee]):
    model = Employee  # Фиксируем модель для базового класса

    async def get_by_username(self, username: str) -> Optional[Employee]:
        """Поиск сотрудника по имени пользователя (для авторизации)"""
        stmt = select(Employee).where(Employee.username == username)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: int) -> Optional[Employee]:
        """Поиск сотрудника по ID с жадной загрузкой его департамента"""
        stmt = (
            select(Employee)
            .where(Employee.id == user_id)
            .options(selectinload(Employee.department))
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_all_employees_with_departments(self) -> List[Employee]:
        """Получение списка всех сотрудников вместе с их департаментами для таблицы админа"""
        stmt = select(Employee).options(selectinload(Employee.department))
        result = await self.db.execute(stmt)
        return result.scalars().all()

    async def create_employee(self, data: dict) -> Employee:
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
        result = await self.db.execute(stmt)
        return result.scalar() or 0

    async def get_all_departments(self) -> List[Department]:
        """Получение списка всех департаментов системы"""
        stmt = select(Department)
        result = await self.db.execute(stmt)
        return result.scalars().all()