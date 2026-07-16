# app\routes\auth_hr\departments.py
from fastapi import APIRouter, Request, Depends, HTTPException, status, Form
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user, role_required
from app.models import UserRole, Employee, Department
from app.repositories import DepartmentRepository

router = APIRouter(
    prefix="/admin/departments",
    tags=["admin-departments"],
    dependencies=[Depends(role_required([UserRole.SUPER_ADMIN]))]
)

@router.get("", response_class=HTMLResponse)
async def admin_departments(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Главная страница списка отделов (департаментов)"""
    dept_repo = DepartmentRepository(db)
    departments = await dept_repo.get_all_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="auth_hr/departments_page.html",
        context={"request": request, "current_user": user, "departments": departments}
    )

@router.post("/create", response_class=HTMLResponse)
async def create_department(
    request: Request,
    db: AsyncSession = Depends(get_db),
    name: str = Form(...),
    description: str = Form(None)
):
    """Создание нового отдела с частичным HTMX-рендером списка"""
    dept_repo = DepartmentRepository(db)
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
        
    departments = await dept_repo.get_all_departments()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/dept_list.html",
        context={
            "request": request,
            "departments": departments,
            "error": error_msg,
            "success": success_msg
        }
    )