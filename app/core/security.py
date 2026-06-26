import os
import bcrypt
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, status
from jose import JWTError, jwt
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.company import Employee, UserRole
from app.repositories.user import UserRepository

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


def create_access_token(data: dict) -> str:
    """Создание JWT токена доступа"""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS)
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def _unauthorized(request: Request) -> HTTPException:
    if request.headers.get("HX-Request"):
        return HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            headers={"HX-Redirect": "/auth/login"},
        )
    return HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("access_token")
    if not token:
        raise _unauthorized(request)

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise _unauthorized(request)
    except JWTError:
        raise _unauthorized(request)

    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(int(user_id))

    if not user:
        raise _unauthorized(request)

    if not user.is_active:
        raise _unauthorized(request)

    now = datetime.now(timezone.utc).replace(tzinfo=None)
    should_update = (
        user.last_seen is None
        or (now - user.last_seen).total_seconds() >= _LAST_SEEN_UPDATE_SECONDS
    )
    if should_update:
        user.last_seen = now
        await db.commit()

    return user

def role_required(allowed_roles: list[UserRole]):
    """Фабрика зависимостей для FastAPI"""
    async def role_checker(current_user: Employee = Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="У вас недостаточно прав",
            )
        return current_user
    return role_checker