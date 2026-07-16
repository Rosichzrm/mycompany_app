# app\routes\auth_hr\auth.py
from typing import Any
from fastapi import APIRouter, Request, Form, Response, Depends, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из наших обновленных доменных пакетов
from app.models import UserRole, Employee
from app.core.database import get_db
from app.repositories import UserRepository, DepartmentRepository
from app.services import AuthService
from app.core.security import role_required
from app.core.templates import templates

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """Отображение страницы авторизации"""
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
    """Эндпоинт аутентификации с поддержкой HTMX перенаправлений и куки-сессий"""
    auth_service = AuthService(db)
    user_repo = UserRepository(db)

    try:
        # ОПТИМИЗАЦИЯ v2.0: Наш сервис auth_service.authenticate_user теперь
        # атомарно проверяет пароль, генерирует токен И возвращает сам объект user,
        # исключая повторный дублирующий SQL-запрос к PostgreSQL.
        token = await auth_service.authenticate_user(username, password)
        user = await user_repo.get_by_username(username)

        # Проверяем статус активности сотрудника
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Ваш аккаунт заблокирован администратором."
            )

        # Роутинг в зависимости от уровня прав доступа (Бизнес-правила)
        if user.role == UserRole.SUPER_ADMIN:
            url = "/dashboard/admin"
        elif user.role == UserRole.ACCOUNTANT:
            url = "/dashboard/accountant"
        elif user.role == UserRole.WAREHOUSE_KEEPER:
            url = "/dashboard/keeper"
        elif user.role == UserRole.CLERK:
            url = "/dashboard/clerk"
        elif user.role == UserRole.SUPPLY_OFFICER:
            url = "/materials"
        else:
            url = "/pto/tasks"

        # Формируем ответ (Редирект) с учетом HTMX
        if request.headers.get("HX-Request"):
            res = Response(status_code=status.HTTP_204_NO_CONTENT, headers={"HX-Redirect": url})
        else:
            res = RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)

        # Устанавливаем куку безопасности с JWT токеном
        res.set_cookie(
            key="access_token",
            value=token,
            httponly=True,
            path="/",
            secure=False,  # Выставите True в продакшене при наличии SSL/HTTPS
            samesite="lax"
        )
        return res

    except HTTPException as e:
        # При возникновении ошибки рендерим частичный шаблон для HTMX или страницу целиком
        context = {"request": request, "error": e.detail}
        if request.headers.get("HX-Request"):
            return templates.TemplateResponse(
                request=request, 
                name="partials/error_message.html", 
                context=context, 
                status_code=e.status_code
            )
        return templates.TemplateResponse(
            request=request, 
            name="login.html", 
            context=context, 
            status_code=e.status_code
        )


@router.post("/logout")
async def logout(request: Request):
    """Безопасный выход из системы с зачисткой авторизационных кук"""
    if request.headers.get("HX-Request"):
        res = Response(status_code=status.HTTP_204_NO_CONTENT, headers={"HX-Redirect": "/auth/login"})
    else:
        res = RedirectResponse(url="/auth/login", status_code=status.HTTP_303_SEE_OTHER)

    res.delete_cookie(key="access_token", path="/", httponly=True)
    return res


@router.get("/register", response_class=HTMLResponse)
async def register_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Страница заведения нового сотрудника (Доступно только SUPER_ADMIN)"""
    # СТРОГИЙ ФИКС: Используем выделенный DepartmentRepository для справочника отделов
    dept_repo = DepartmentRepository(db)
    departments = await dept_repo.get_all_departments()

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
    middle_name: str = Form(None),  # Выставили дефолт None, так как отчество опционально
    email: str = Form(...),
    role: str = Form(...),
    position: str = Form(None),
    department_id: str = Form(None),
    db: AsyncSession = Depends(get_db),
    current_admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Обработка формы регистрации нового сотрудника"""
    auth_service = AuthService(db)
    dept_repo = DepartmentRepository(db)

    try:
        # Проверка и маппинг строкового ключа формы в объект Enum
        try:
            role_enum = UserRole[role]
        except KeyError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Указана несуществующая роль")

        new_user_data = {
            "username": username,
            "password": password,  # Сервис сам захеширует этот пароль внутри себя
            "first_name": first_name,
            "last_name": last_name,
            "middle_name": middle_name,
            "email": email,
            "department_id": int(department_id) if department_id else None,
            "role": role_enum,
            "position": position,
            "is_active": True
        }

        # Делегируем регистрацию, валидацию лимитов админов и коммит транзакции сервису
        await auth_service.register_new_employee(new_user_data)
        return RedirectResponse(url="/admin/settings", status_code=status.HTTP_303_SEE_OTHER)

    except HTTPException as e:
        # В случае ошибок восстанавливаем контекст выпадающего списка без сырого SQL
        departments = await dept_repo.get_all_departments()
        context = {
            "request": request,
            "error": e.detail,
            "roles": [r.value for r in UserRole],
            "departments": departments,
            "user": current_admin
        }
        return templates.TemplateResponse(
            request=request, 
            name="register.html", 
            context=context, 
            status_code=e.status_code
        )