import os
from fastapi import APIRouter, Request, Form, Response, Depends, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.company import UserRole, Employee
from app.core.database import get_db
from app.repositories.user import UserRepository
from app.services.auth import AuthService
from app.core.security import role_required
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
    auth_service = AuthService(db)
    user_repo = UserRepository(db)
    
    try:
        # Вызываем бизнес-логику проверки пароля и генерации токена
        token = await auth_service.authenticate_user(username, password)
        
        # Получаем пользователя для определения его роли и пути перенаправления
        user = await user_repo.get_by_username(username)
        
        # Проверяем статус активности сотрудника
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail="Ваш аккаунт заблокирован администратором."
            )

        # Роутинг в зависимости от уровня прав доступа
        if user.role in [UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]:
            url = "/dashboard"
        elif user.role == UserRole.WAREHOUSE_KEEPER:
            url = "/dashboard"
        elif user.role == UserRole.CLERK:
            url = "/dashboard"
        elif user.role == UserRole.SUPPLY_OFFICER:
            url = "/materials"
        else:
            url = "/pto/tasks"
       
        # Формируем ответ (Редирект)
        if request.headers.get("HX-Request"):
            # Если это запрос от HTMX, заставляем его перенаправить всю страницу целиком
            res = Response(status_code=status.HTTP_204_NO_CONTENT, headers={"HX-Redirect": url})
        else:
            res = RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)
        
        # Устанавливаем куку с JWT
        res.set_cookie(
            key="access_token",
            value=token,
            httponly=True,
            path="/",
            secure=False,  # Выставите True в продакшене при наличии HTTPS
            samesite="lax"
        )
        return res

    except HTTPException as e:
        # При возникновении ошибки рендерим partial для HTMX или страницу целиком для обычного GET
        context = {"request": request, "error": e.detail}
        if request.headers.get("HX-Request"):
            return templates.TemplateResponse(request=request, name="partials/error_message.html", context=context, status_code=e.status_code)
        return templates.TemplateResponse(request=request, name="login.html", context=context, status_code=e.status_code)


@router.post("/logout")
async def logout(request: Request):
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
    user_repo = UserRepository(db)
    # Заменяем сырой SQL-вызов на метод репозитория
    departments = await user_repo.get_all_departments()
    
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
    middle_name: str = Form(...),
    email: str = Form(...),
    role: str = Form(...),
    position: str = Form(...),
    department_id: str = Form(None),
    db: AsyncSession = Depends(get_db),
    current_admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    auth_service = AuthService(db)
    user_repo = UserRepository(db)
    
    try:
        # Маппинг строкового ключа формы в объект Enum
        try:
            role_enum = UserRole[role]
        except KeyError:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Указана несуществующая роль")

        new_user_data = {
            "username": username,
            "password": password,  # Сервис сам захэширует этот пароль внутри себя
            "first_name": first_name,
            "last_name": last_name,
            "middle_name": middle_name,
            "email": email,
            "department_id": int(department_id) if department_id else None,
            "role": role_enum,
            "position": position,
            "is_active": True
        }
        
        # Делегируем всю регистрацию, проверки лимитов и транзакцию сервису
        await auth_service.register_new_employee(new_user_data)
        return RedirectResponse(url="/admin/settings", status_code=status.HTTP_303_SEE_OTHER)

    except HTTPException as e:
        # В случае ошибки восстанавливаем выпадающий список департаментов без сырого SQL
        departments = await user_repo.get_all_departments()
        context = {
            "request": request,
            "error": e.detail,
            "roles": [r.value for r in UserRole],
            "departments": departments,
            "user": current_admin
        }
        return templates.TemplateResponse(request=request, name="register.html", context=context, status_code=e.status_code)