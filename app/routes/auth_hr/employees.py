# app\routes\auth_hr\employees.py
from datetime import datetime, timezone
from typing import Any
from fastapi import APIRouter, Request, Depends, HTTPException, status, Form
from fastapi.responses import HTMLResponse, Response, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user, role_required, hash_password
from app.models import UserRole, Employee
from app.repositories import UserRepository, DepartmentRepository

router = APIRouter(
    prefix="/admin/employees",
    tags=["admin-employees"],
    dependencies=[Depends(role_required([UserRole.SUPER_ADMIN]))]
)

@router.get("", response_class=HTMLResponse)
async def admin_employees(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Главная страница списка сотрудников"""
    user_repo = UserRepository(db)
    dept_repo = DepartmentRepository(db)
    
    employees = await user_repo.get_all_employees_with_departments()
    departments = await dept_repo.get_all_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="auth_hr/manage_employees.html",
        context={
            "request": request,
            "current_user": user,
            "employees": employees,
            "departments": departments,
            "roles": [r.value for r in UserRole],
        }
    )

@router.get("/table", response_class=HTMLResponse)
async def get_employees_table(
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Получение только строк таблицы сотрудников для HTMX"""
    user_repo = UserRepository(db)
    employees = await user_repo.get_all_employees_with_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/employees_table_rows.html",
        context={"request": request, "employees": employees}
    )

@router.post("/toggle-status/{user_id}", response_class=HTMLResponse)
async def toggle_user_status(
    request: Request,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: Employee = Depends(get_current_user)
):
    """Включение/выключение активности аккаунта"""
    if user_id == admin.id:
        return Response(status_code=status.HTTP_400_BAD_REQUEST, headers={"HX-Trigger": "showErrorSelfBlock"})
        
    user_repo = UserRepository(db)
    user = await user_repo.get_by_id(user_id)
    
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")
    
    user.is_active = not user.is_active
    await db.commit()
    await db.refresh(user)
    
    return templates.TemplateResponse(
        request=request,
        name="partials/employees_table_rows.html",
        context={
            "request": request,
            "employees": [user],
            "current_time": datetime.now(timezone.utc)  # ФИКС: Передаем timezone-aware время
        }
    )

@router.delete("/delete/{user_id}")
async def delete_employee(
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: Employee = Depends(get_current_user)
):
    """Каскадное удаление учетной записи сотрудника через репозиторий"""
    if user_id == admin.id:
        return Response(status_code=status.HTTP_400_BAD_REQUEST)
    
    user_repo = UserRepository(db)
    success = await user_repo.delete(user_id)
    if success:
        await db.commit()
        return Response(status_code=status.HTTP_200_OK)
    return Response(status_code=status.HTTP_404_NOT_FOUND)

@router.get("/manage/user/{emp_id}", response_class=HTMLResponse)
async def edit_user_profile_page(
    emp_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Окно изменения учетных данных, должности и пароля сотрудника"""
    user_repo = UserRepository(db)
    dept_repo = DepartmentRepository(db)
    
    target_employee = await user_repo.get_by_id(emp_id)
    if not target_employee:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")
        
    departments = await dept_repo.get_all_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="auth_hr/edit_user.html",
        context={
            "request": request,
            "current_user": user,
            "target_employee": target_employee,
            "departments": departments,
            "all_roles": [r.value for r in UserRole]
        }
    )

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
    db: AsyncSession = Depends(get_db)
):
    """Сохранение кадровых изменений сотрудника"""
    user_repo = UserRepository(db)
    emp = await user_repo.get_by_id(emp_id)
    
    if not emp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Сотрудник не найден")
        
    emp.first_name = first_name
    emp.last_name = last_name
    emp.middle_name = middle_name
    emp.username = username
    emp.position = position
    emp.role = UserRole(role)
    emp.department_id = department_id
    
    if plain_password and plain_password.strip():
        emp.hashed_password = hash_password(plain_password)
        
    await db.commit()
    return RedirectResponse(url="/dashboard/manage", status_code=status.HTTP_303_SEE_OTHER)