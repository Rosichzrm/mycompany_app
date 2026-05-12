from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from app.core.templates import templates
from app.models.company import UserRole, Employee, Department 
# Мы создадим эту зависимость чуть ниже 
from app.core.security import get_current_user, role_required
from sqlalchemy import select
from app.core.database import get_db
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from datetime import datetime

from fastapi.responses import HTMLResponse, RedirectResponse  # <-- Добавьте RedirectResponse сюда

router = APIRouter(prefix="/admin", tags=["admin"])

@router.get("/settings", response_class=HTMLResponse)
async def admin_settings(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    result = await db.execute(select(Department))
    departments = result.scalars().all()
 
    return templates.TemplateResponse(
        request = request,
        name = "admin_settings.html", 
        context = {
            "user": user,
            "roles": [r.value for r in UserRole],
            "departments": departments
        }
    )
@router.post("/departments/create")
async def create_department(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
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
        error_msg = "Ошибка: такой отдел уже есть"

    # 2. Получаем обновленный список для рендера
    result = await db.execute(select(Department).order_by(Department.id.desc()))
    departments = result.scalars().all()

    # 3. Возвращаем ТОЛЬКО частичный шаблон
    return templates.TemplateResponse(
        request=request,
        name="partials/dept_list.html",
        context={
            "departments": departments,
            "error": error_msg,
            "success": success_msg
        }
    )

# --- РАЗДЕЛ СОТРУДНИКИ ---
   
@router.get("/employees", response_class=HTMLResponse)
async def admin_employees(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    result = await db.execute(select(Employee).order_by(Employee.last_name))
    employees = result.scalars().all()
    result_depts = await db.execute(select(Department))
    departments = result_depts.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/employees_page.html", 
        context={
            "user": user,
            "employees": employees,
            "departments": departments,
            "roles": [r.value for r in UserRole],
            "now": datetime.utcnow()
        }
    )
    
@router.get("/employees/table")
async def get_employees_table(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    result = await db.execute(select(Employee)
        .options(selectinload(Employee.department))
        .order_by(Employee.last_name)
    )
    employees = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/employees_table_rows.html",
        context={
            "employees": employees, 
            "now": datetime.utcnow()
        }
    )
@router.post("/employees/toggle-status/{user_id}")
async def toggle_user_status(
    request: Request,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    # 1. Находим сотрудника
    result = await db.execute(
        select(Employee)
        .options(selectinload(Employee.department))
        .where(Employee.id == user_id)
    )
    user = result.scalar_one_or_none()
    
    if not user:
        raise HTTPException(status_code=404, detail="Сотрудник не найден")

    # 2. Не даем админу заблокировать самого себя
    if user.id == admin.id:
        return Response(status_code=400, headers={"HX-Trigger": "showErrorSelfBlock"})

    # 3. Меняем статус
    user.is_active = not user.is_active
    await db.commit()
    await db.refresh(user)

    # 4. Возвращаем только ОДНУ строку для обновления таблицы
    # Для этого в partials/employees_table_rows.html должен быть доступен цикл по одному элементу
    return templates.TemplateResponse(
        request=request,
        name="partials/employees_table_rows.html",
        context={
            "employees": [user], 
            "now": datetime.utcnow()
        }
    )
@router.delete("/employees/delete/{user_id}")
async def delete_employee(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    if user_id == admin.id:
        return Response(status_code=400) # Нельзя удалить себя
        
    user = await db.get(Employee, user_id)
    if user:
        await db.delete(user)
        await db.commit()
    return Response(status_code=200) # Удалит строку из таблицы благодаря hx-swap

# --- РАЗДЕЛ ОТДЕЛЫ ---
    
@router.get("/departments", response_class=HTMLResponse)
async def admin_departments(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    result = await db.execute(select(Department).order_by(Department.name))
    departments = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/departments_page.html", 
        context={
            "user": user,
            "departments": departments
        }
    )