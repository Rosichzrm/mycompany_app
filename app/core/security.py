from fastapi import Depends, HTTPException, status, Request
from jose import jwt, JWTError
from datetime import datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import update
from app.models.company import Employee, UserRole
from app.repositories.user import UserRepository
from app.core.database import get_db
# Импортируем константы из вашего сервиса
from app.services.auth import SECRET_KEY, ALGORITHM 

async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)):
    token = request.cookies.get("access_token")
    if not token:
        if request.headers.get("HX-Request"):
            raise HTTPException(status_code=401, headers={"HX-Redirect": "/auth/login"})
        raise HTTPException(status_code=401)

    try:
        # Теперь ключ всегда совпадает с тем, что использовался при создании
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401)
    except JWTError:
        raise HTTPException(status_code=401)
        
    user_repo = UserRepository(Employee, db) 
    user = await user_repo.get_by_id(int(user_id))
    
    if not user:
        raise HTTPException(status_code=401)
        
    # ПРОВЕРКА БЛОКИРОВКИ
    if not user.is_active:
        # Если это HTMX запрос, отправляем редирект через заголовок
        if request.headers.get("HX-Request"):
            raise HTTPException(status_code=401, headers={"HX-Redirect": "/auth/login"})
        raise HTTPException(status_code=401)
        
    # Обновляем время активности
    user.last_seen = datetime.utcnow()
    await db.commit() 
 
    return user

def role_required(allowed_roles: list[UserRole]):
    async def role_checker(current_user: Employee = Depends(get_current_user)):
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="У вас недостаточно прав"
            )
        return current_user
    return role_checker
