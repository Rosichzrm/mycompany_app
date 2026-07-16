# app\services\auth_hr\auth.py
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories import UserRepository
from app.core import security
from app.models import Employee, UserRole

class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repo = UserRepository(db)

    async def authenticate_user(self, username: str, plain_password: str) -> str:
        """
        Бизнес-логика входа: проверка существования пользователя, 
        верификация пароля и генерация JWT-токена.
        """
        user = await self.user_repo.get_by_username(username)
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, 
                detail="Неверное имя пользователя или пароль"
            )
            
        # Проверяем пароль утилитой из core.security
        if not security.verify_password(plain_password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, 
                detail="Неверное имя пользователя или пароль"
            )
            
        # Генерируем токен, записывая в sub уникальный ID пользователя (для get_current_user)
        token = security.create_access_token(data={"sub": str(user.id), "role": user.role.name})
        return token

    async def register_new_employee(self, employee_data: dict) -> Employee:
        """
        Бизнес-логика регистрации нового сотрудника с проверкой системных ограничений.
        Управляет транзакцией СУБД (commit/rollback).
        """
        existing_user = await self.user_repo.get_by_username(employee_data["username"])
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, 
                detail="Пользователь с таким именем уже существует"
            )

        # Бизнес-правило системы: Не более 3 Супер-Администраторов
        if employee_data.get("role") == UserRole.SUPER_ADMIN:
            admin_count = await self.user_repo.count_super_admins()
            if admin_count >= 3:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail="Достигнут лимит Супер-Администраторов в системе"
                )

        # Хешируем пароль утилитой ядра перед отправкой данных в репозиторий
        employee_data["hashed_password"] = security.hash_password(employee_data.pop("password"))

        try:
            new_user = await self.user_repo.create_employee(employee_data)
            await self.db.commit()  # Фиксируем транзакцию только при успешном завершении всех шагов
            await self.db.refresh(new_user)  # Обновляем объект, чтобы подтянуть сгенерированные БД поля
            return new_user
        except Exception:
            await self.db.rollback()  # Откатываем транзакцию в случае любой непредвиденной ошибки БД
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Ошибка при сохранении пользователя в базу данных"
            )