# app\core\security.py
import os
import bcrypt
import jwt  # Заменили устаревший python-jose на современный pyjwt
from datetime import datetime, timedelta, timezone
from typing import Any, Union

from fastapi import Depends, HTTPException, Request, status, WebSocket
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models import Employee, UserRole
from app.repositories import DocumentRepository

SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-key-123")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 8
_LAST_SEEN_UPDATE_SECONDS = 120


def hash_password(password: str) -> str:
    """Хеширование пароля: строка -> хешированная строка для БД"""
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(pwd_bytes, salt).decode('utf-8')


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Проверка пароля: сырой пароль vs хеш из базы"""
    try:
        return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))
    except Exception:
        return False


def create_access_token(data: dict[str, Any]) -> str:
    """Создание JWT токена доступа"""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    # В pyjwt метод encode возвращает чистую строку str по умолчанию
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def _unauthorized(request: Request) -> HTTPException:
    """Вспомогательная функция для генерации 401 ошибки с поддержкой HTMX"""
    if request.headers.get("HX-Request"):
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"HX-Redirect": "/auth/login"},
        )
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> Employee:
    """Извлекает текущего пользователя из JWT сессии куки, проверяет права и обновляет лог активности"""
    token = request.cookies.get("access_token")
    # Если это сокет и куки пустые, вытаскиваем из заголовков HTTP-хендшейка
    if not token:
        cookie_header = request.headers.get("cookie", "")
        if "access_token=" in cookie_header:
            for cookie in cookie_header.split(";"):
                cookie = cookie.strip()
                if cookie.startswith("access_token="):
                    token = cookie.split("=")[1]  # Забираем само значение токена
                    break

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise _unauthorized(request)
    except jwt.InvalidTokenError:  # Исключение современной библиотеки pyjwt
        raise _unauthorized(request)

    # ОПТИМИЗАЦИЯ v2.0: Используем нативный кэширующий метод сессии вместо тяжелого селекта репозитория
    user = await db.get(Employee, int(user_id))

    if not user or not user.is_active:
        raise _unauthorized(request)

    # СТРОГИЙ ФИКС: Сохраняем полноценную дату с таймзоной UTC под требования PostgreSQL TIMESTAMPTZ
    now = datetime.now(timezone.utc)
    should_update = (
        user.last_seen is None
        or (now - user.last_seen).total_seconds() >= _LAST_SEEN_UPDATE_SECONDS
    )
    if should_update:
        user.last_seen = now
        await db.commit()

    # Оптимизировали импорт доменного репозитория из общего пакета
    doc_repo = DocumentRepository(db)
    
    # Записываем количество открытых задач в стейт запроса для отображения бэйджей
    request.state.task_badge = await doc_repo.get_user_tasks_count(user.id, user.role.value)

    return user


def role_required(allowed_roles: list[UserRole]):
    """Фабрика зависимостей (РБАК) для FastAPI для разграничения прав доступа"""
    async def role_checker(current_user: Employee = Depends(get_current_user)) -> Employee:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="У вас недостаточно прав",
            )
        return current_user
    return role_checker