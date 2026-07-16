# app\routes\admin.py
from datetime import datetime, timezone
from fastapi import APIRouter, Request, Depends, HTTPException, status, Form
from fastapi.responses import HTMLResponse, Response, RedirectResponse
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload
from sqlalchemy.orm.attributes import flag_modified

from app.core.database import get_db
from app.core.templates import templates
from app.core import security
from app.core.security import get_current_user, role_required
from app.models.company import UserRole, Employee, Department, SystemSetting
from app.models.dashboard import DashboardWidget
from app.repositories.user import UserRepository
from app.models.audit import AuditLog

router = APIRouter(
    prefix="/admin", 
    tags=["admin"],
    dependencies=[Depends(role_required([UserRole.SUPER_ADMIN]))] # Закрыли весь файл для обычных юзеров!
)

# --- НАСТРОЙКИ СИСТЕМЫ И ПАНЕЛЬ УПРАВЛЕНИЯ ---

@router.get("/settings", response_class=HTMLResponse)
async def get_admin_settings_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Отображение панели управления для SUPER_ADMIN с предзагрузкой всех настроек"""
    stmt_settings = select(SystemSetting)
    res_settings = await db.execute(stmt_settings)
    settings_rows = res_settings.scalars().all()
    
    context_settings = {item.setting_key: item.value for item in settings_rows}

    # stmt_widget = select(DashboardWidget).where(DashboardWidget.widget_key == "monthly_report_block")
    # res_widget = await db.execute(stmt_widget)
    # widget = res_widget.scalar_one_or_none()
    # allowed_roles = widget.allowed_roles if widget else []

    return templates.TemplateResponse(
        request=request,
        name="admin_settings.html",
        context={
            "request": request,
            "current_user": current_user,
            "all_roles": list(UserRole),
            # "allowed_roles": allowed_roles,
            "app_branding": context_settings.get("app_branding", {}),
            "company_info": context_settings.get("company_info", {}),
            "file_storage": context_settings.get("file_storage", {}),
            "processes_tasks": context_settings.get("processes_tasks", {})
        }
    )

@router.post("/change-password")
async def change_password(
    current_password: str = Form(...),
    new_password: str = Form(...),
    current_user: Employee = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Смена пароля текущего пользователя с валидацией старого пароля"""
    if not security.verify_password(current_password, current_user.hashed_password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Текущий пароль указан неверно")
        
    current_user.hashed_password = security.hash_password(new_password)
    await db.commit()
    return {"message": "Пароль успешно обновлен"}    
   
@router.post("/update-system-config/{config_key}", response_class=HTMLResponse)
async def update_config(
    config_key: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Обновление системных конфигураций JSON из HTMX-формы"""
    form_data = await request.form()
    
    stmt = select(SystemSetting).where(SystemSetting.setting_key == config_key)
    res = await db.execute(stmt)
    setting = res.scalar_one_or_none()
    
    if not setting:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Конфигурация не найдена")

    new_payload = {}
    if config_key == "app_branding":
        new_payload = {
            "title": form_data.get("title", "Система Учета ТМЦ"),
            "theme": form_data.get("theme", "default")
        }
    elif config_key == "company_info":
        new_payload = {
            "name": form_data.get("name", ""),
            "inn": form_data.get("inn", ""),
            "kpp": form_data.get("kpp", "")
        }
    elif config_key == "file_storage":
        new_payload = {
            "max_file_size_mb": int(form_data.get("max_file_size_mb", 50)),
            "allowed_extensions": form_data.getlist("allowed_extensions")
        }
    elif config_key == "processes_tasks":
        new_payload = {
            "auto_archive_days": int(form_data.get("auto_archive_days", 30)),
            "require_manager_approval": form_data.get("require_manager_approval") == "true"
        }

    setting.value = new_payload
    flag_modified(setting, "value")
    await db.commit()
    
    return HTMLResponse(
        content='<div class="alert alert-success p-2 small m-0 shadow-2xs">'
                '<i class="bi bi-check-circle-fill me-1"></i> Настройки успешно применены!'
                '</div>'
    )
    
    # --- РАЗДЕЛ СОТРУДНИКИ ---
   
@router.get("/employees", response_class=HTMLResponse)
async def admin_employees(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Главная страница списка сотрудников"""
    user_repo = UserRepository(db)
    employees = await user_repo.get_all_employees_with_departments()
    departments = await user_repo.get_all_departments()
    
    return templates.TemplateResponse(
        request=request,
        # name="admin/employees_page.html",
        name="dashboard/manage_employees.html",         
        context={
            "request": request,
            "current_user": user,
            "employees": employees,
            "departments": departments,
            "roles": [r.value for r in UserRole],
        }
    )
    
@router.get("/employees/table")
async def get_employees_table(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Получение только строк таблицы сотрудников для HTMX"""
    user_repo = UserRepository(db)
    employees = await user_repo.get_all_employees_with_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/employees_table_rows.html",
        context={"request": request, "employees": employees}
    )

@router.post("/employees/toggle-status/{user_id}")
async def toggle_user_status(
    request: Request,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: Employee = Depends(get_current_user)
):
    """Включение/выключение активности аккаунта"""
    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(user_id)
    
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")

    if user.id == admin.id:
        return Response(status_code=status.HTTP_400_BAD_REQUEST, headers={"HX-Trigger": "showErrorSelfBlock"})

    user.is_active = not user.is_active
    await db.commit()
    await db.refresh(user)

    return templates.TemplateResponse(
        request=request,
        name="partials/employees_table_rows.html",
        context={
            "request": request,
            "employees": [user], 
            "current_time": datetime.now(timezone.utc).replace(tzinfo=None)
        }
    )

@router.delete("/employees/delete/{user_id}")
async def delete_employee(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: Employee = Depends(get_current_user)
):
    """Каскадное удаление учетной записи сотрудника"""
    if user_id == admin.id:
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
        
    user_repo = UserRepository(db)
    success = await user_repo.delete(user_id)
    if success:
        await db.commit()
        return Response(status_code=status.HTTP_200_OK)
    return Response(status_code=status.HTTP_404_NOT_FOUND)

# --- РАЗДЕЛ ОТДЕЛЫ ---
    
@router.get("/departments", response_class=HTMLResponse)
async def admin_departments(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Главная страница списка отделов (департаментов)"""
    user_repo = UserRepository(db)
    departments = await user_repo.get_all_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/departments_page.html", 
        context={"request": request, "current_user": user, "departments": departments}
    )

@router.post("/departments/create")
async def create_department(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Создание нового отдела с частичным HTMX-рендером списка"""
    form = await request.form()
    name = form.get("name")
    description = form.get("description")
    
    error_msg = None
    success_msg = None
    
    try:
        new_dept = Department(name=name, description=description)
        db.add(new_dept)
        await db.commit()
        success_msg = f"Отдел '{name}' успешно создан"
    except IntegrityError:
        await db.rollback()
        error_msg = f"Ошибка: Отдел '{name}' уже существует"
    except Exception:
        await db.rollback()
        error_msg = "Ошибка при создании отдела"

    user_repo = UserRepository(db)
    departments = await user_repo.get_all_departments()

    return templates.TemplateResponse(
        request=request,
        name="partials/dept_list.html",
        context={
            "request": request,
            "departments": departments,
            "error": error_msg,
            "success": success_msg
        }
    )
@router.get("/audit-logs", response_class=HTMLResponse)
async def get_audit_logs(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN])) # Только для главного админа
):
    """Просмотр журнала аудита ERP-системы"""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)
    res = await db.execute(stmt)
    logs = res.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/audit_logs_table.html", # Или кусочек partial для вставки через htmx
        context={
            "request": request, 
            "logs": logs,
            "current_user": current_user
        }
    )
    
@router.get("/audit-logs/search", response_class=HTMLResponse)
async def search_audit_logs(
    request: Request,
    search: str = "", # Ловим строку поиска из hx-get
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Интерактивный поиск по журналу аудита"""
    stmt = select(AuditLog)
    
    if search.strip():
        # "Живой" поиск по ФИО, типу действия или деталям операции
        search_filter = f"%{search}%"
        stmt = stmt.where(
            or_(
                AuditLog.operator_fio.ilike(search_filter),
                AuditLog.action.ilike(search_filter),
                AuditLog.details.ilike(search_filter)
            )
        )
        
    stmt = stmt.order_by(AuditLog.created_at.desc()).limit(100)
    res = await db.execute(stmt)
    logs = res.scalars().all()
    
    # Возвращаем ТОЛЬКО строки таблицы для бесшовной замены через HTMX
    return templates.TemplateResponse(
        request=request,
        name="partials/audit_logs_rows.html",
        context={"request": request, "logs": logs, "current_user": current_user}
    )
    
# 1. СТРАНИЦА РЕДАКТИРОВАНИЯ ДАННЫХ КОНКРЕТНОГО СОТРУДНИКА (GET)

@router.get("/manage/user/{emp_id}", response_class=HTMLResponse)
async def edit_user_profile_page(
    emp_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Окно изменения учетных данных, должности и пароля сотрудника"""
    if user.role != UserRole.SUPER_ADMIN:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    # Загружаем данные сотрудника вместе с его текущим департаментом
    stmt = select(Employee).options(joinedload(Employee.department)).where(Employee.id == emp_id)
    res = await db.execute(stmt)
    target_employee = res.scalar_one_or_none()

    if not target_employee:
        raise HTTPException(status_code=404, detail="Сотрудник не найден")

    # Вытаскиваем список всех отделов для выпадающего списка формы
    dept_stmt = select(Department).order_by(Department.name.asc())
    dept_res = await db.execute(dept_stmt)
    departments = dept_res.scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="admin/edit_user.html",
        context={
            "request": request,
            "current_user": user,
            "target_employee": target_employee,
            "departments": departments,
            "all_roles": [r.value for r in UserRole]
        }
    )
    
# 2. ЭНДПОИНТ СОХРАНЕНИЯ ПРОФИЛЯ ПОЛЬЗОВАТЕЛЯ (POST)
@router.post("/manage/user/{emp_id}/save")
async def save_user_profile_changes(
    emp_id: int,
    first_name: str = Form(...),
    last_name: str = Form(...),
    middle_name: str = Form(None),
    username: str = Form(...),
    position: str = Form(None),
    role: str = Form(...),
    department_id: int = Form(None),
    plain_password: str = Form(None),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Сохранение кадровых изменений сотрудника в СУБД PostgreSQL 17"""
    if user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(status_code=403, detail="Действие запрещено")

    stmt = select(Employee).where(Employee.id == emp_id)
    res = await db.execute(stmt)
    emp = res.scalar_one_or_none()

    if not emp:
        raise HTTPException(status_code=404, detail="Сотрудник не найден")

    # Перезаписываем поля
    emp.first_name = first_name
    emp.last_name = last_name
    emp.middle_name = middle_name
    emp.username = username
    emp.position = position
    emp.role = UserRole(role)
    emp.department_id = department_id

    if plain_password and plain_password.strip():
        from app.core.security import hash_password
        emp.hashed_password = hash_password(plain_password)
        if hasattr(emp, 'plain_password'):
            emp.plain_password = plain_password

    await db.commit()
    return RedirectResponse(url="/dashboard/manage", status_code=status.HTTP_303_SEE_OTHER)