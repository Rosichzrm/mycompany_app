import os
from fastapi import APIRouter, Request, Form, Response, Depends, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
# from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.company import UserRole, Employee, Department 
from app.core.database import get_db
from app.repositories.user import UserRepository
from app.services.auth import SECRET_KEY, ALGORITHM, verify_password, create_access_token
from app.core.security import get_current_user, role_required
from app.core.templates import templates
from jose import jwt, JWTError
from app.schemas.user import UserCreate
from app.services.auth import hash_password

router = APIRouter(prefix="/auth", tags=["auth"])

base_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
template_path = os.path.join(base_dir, "app", "templates")
# templates = Jinja2Templates(directory=template_path)
# SECRET_KEY = os.getenv("SECRET_KEY", "super-secret-key-123")
# ALGORITHM = "HS256"

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    # Мы передаем ТОЛЬКО request. Никаких других переменных.
    return templates.TemplateResponse(
        request=request,
        name = "login.html", 
        context = {"request": request}
    )

@router.post("/login")
async def login(
    request: Request,
    response: Response,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    user_repo = UserRepository(Employee, db)
    user = await user_repo.get_by_username(username)
    
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse(
            request = request,
            name = "login.html", 
            context = { 
                "error": "Неверный логин или пароль"
            }
        )
    # ПРОВЕРКА БЛОКИРОВКИ ПРИ ВХОДЕ
    if not user.is_active:
        return templates.TemplateResponse(
            request = request,
            name = "login.html", 
            context = { 
                "error": "Ваш аккаунт заблокирован администратором."
            }
        )

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    
    # Редирект в зависимости от роли
    url = "/admin/settings" if user.role == UserRole.SUPER_ADMIN else "/materials"
    
    res = RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)
    res.set_cookie(key="access_token", value=token, httponly=True)
    return res
    
@router.post("/logout")
async def logout(response: Response):
    # Удаляем куку access_token
    response.delete_cookie(
        key="access_token",
        path="/", # Важно указать путь, если кука ставилась на весь домен
        httponly=True
    )
    # Сообщаем HTMX, что нужно сменить страницу целиком
    return Response(headers={"HX-Redirect": "/auth/login"})
    
@router.get("/register", response_class=HTMLResponse)
async def register_page(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN])) # Только супер-админ!
):
    result = await db.execute(select(Department))
    departments = result.scalars().all()
    
    return templates.TemplateResponse(
        request = request,
        name = "register.html", 
        context = {
            "user": user,
            "roles": [r.value for r in UserRole], # Передаем список новых ролей для Select
            "departments": departments # Теперь список не пустой!
        }
    )

@router.post("/register")
async def register(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    first_name: str = Form(...),
    last_name: str = Form(...),
    email: str = Form(...),
    role: str = Form(...),
    department_id: str = Form(None), # Добавляем это поле
    db: AsyncSession = Depends(get_db),
    current_admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN])) # Защита
):
    user_repo = UserRepository(Employee, db)
    # 1. Проверка уникальности
    existing_user = await user_repo.get_by_username(username)
    if existing_user:
        return templates.TemplateResponse(
            request = request,
            name = "register.html",
            context = {
                "error": "Пользователь с таким логином уже существует",
                "roles": [r.value for r in UserRole],
                "user": current_admin
            }
        )

    # 2. Создание сотрудника с новыми полями
    new_user_data = {
        "username": username,
        "hashed_password": hash_password(password), # Ваша функция хеширования
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "department_id": int(department_id) if department_id else None,
        "role": UserRole(role), # Теперь роли в верхнем регистре, как в базе
        "is_active": True
    }
    
    await user_repo.create_employee(new_user_data)
    
    # 3. Редирект в панель админа
    return RedirectResponse(url="/admin/settings", status_code=status.HTTP_303_SEE_OTHER)
    
    
    
