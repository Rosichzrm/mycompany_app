import os
from fastapi import APIRouter, Request, Form, Response, Depends, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import UserRole, Employee, Department 
from app.core.database import get_db
from app.repositories.user import UserRepository
from app.services.auth import verify_password, create_access_token, hash_password
from app.core.security import get_current_user, role_required
from app.core.templates import templates

router = APIRouter(prefix="/auth", tags=["auth"])

@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html", 
        context={"request": request}
    )

@router.post("/login")
async def login(
    request: Request,
    response: Response,
    username: str = Form(...),
    password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    # КРИТИЧЕСКИЙ ФИКС: репозиторий теперь инициализируется только сессией db
    user_repo = UserRepository(db)
    user = await user_repo.get_by_username(username)
    
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse(
            request=request,
            name="login.html", 
            context={ 
                "request": request,  # Явный проброс request в контекст ошибок
                "error": "Неверный логин или пароль"
            }
        )

    if not user.is_active:
        return templates.TemplateResponse(
            request=request,
            name="login.html", 
            context={ 
                "request": request,
                "error": "Ваш аккаунт заблокирован администратором."
            }
        )

    token = create_access_token({"sub": str(user.id), "role": user.role.value})
    
    # Автоматический редирект в зависимости от уровня прав
    url = "/admin/settings" if user.role == UserRole.SUPER_ADMIN else "/tasks"
    
    res = RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)
    res.set_cookie(key="access_token", value=token, httponly=True, path="/")
    return res
    
@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(
        key="access_token",
        path="/", 
        httponly=True
    )
    return Response(headers={"HX-Redirect": "/auth/login"})
    
@router.get("/register", response_class=HTMLResponse)
async def register_page(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    result = await db.execute(select(Department).order_by(Department.name))
    departments = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="register.html", 
        context={
            "request": request,
            "user": user,
            "roles": [r.value for r in UserRole],
            "departments": departments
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
    department_id: str = Form(None),
    db: AsyncSession = Depends(get_db),
    current_admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    # КРИТИЧЕСКИЙ ФИКС: репозиторий теперь инициализируется только сессией db
    user_repo = UserRepository(db)
    
    existing_user = await user_repo.get_by_username(username)
    if existing_user:
        # Перезапрашиваем отделы для восстановления выпадающего списка при выводе ошибки
        result = await db.execute(select(Department).order_by(Department.name))
        departments = result.scalars().all()
        
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={
                "request": request,
                "error": "Пользователь с таким логином уже существует",
                "roles": [r.value for r in UserRole],
                "departments": departments,  # ФИКС: список отделов не пустеет при ошибках
                "user": current_admin
            }
        )

    new_user_data = {
        "username": username,
        "hashed_password": hash_password(password),
        "first_name": first_name,
        "last_name": last_name,
        "email": email,
        "department_id": int(department_id) if department_id else None,
        "role": UserRole[role],  # Маппинг строкового ключа формы в объект Enum
        "is_active": True
    }
    
    await user_repo.create_employee(new_user_data)
    return RedirectResponse(url="/admin/settings", status_code=status.HTTP_303_SEE_OTHER)
    
    
    
