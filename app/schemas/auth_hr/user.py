# app\schemas\user.py
from pydantic import BaseModel, ConfigDict
# СТРОГИЙ ФИКС: импортируем перечисление из нашей новой структуры доменов
from app.models import UserRole

class UserCreate(BaseModel):
    username: str
    password: str  # Сырой пароль, который придет с фронтенда для хэширования
    first_name: str
    last_name: str
    role: UserRole = UserRole.CLERK
    department_id: int | None = None

    model_config = ConfigDict(from_attributes=True)


class UserOut(BaseModel):
    """Схема безопасного ответа API без выгрузки конфиденциальных полей паролей"""
    id: int
    username: str
    first_name: str
    last_name: str
    role: UserRole
    department_id: int | None
    is_active: bool

    # Позволяет FastAPI автоматически собирать этот JSON из объекта модели Employee
    model_config = ConfigDict(from_attributes=True)