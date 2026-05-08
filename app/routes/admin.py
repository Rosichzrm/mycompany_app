from fastapi import APIRouter, Request, Depends, HTTPException, status
from fastapi.responses import HTMLResponse
from app.core.templates import templates
from app.models.company import UserRole, Employee, Department 
# Мы создадим эту зависимость чуть ниже 
from app.core.security import get_current_user, role_required
from sqlalchemy import select
from app.core.database import get_db
from sqlalchemy.exc import IntegrityError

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
        error_msg = "Произошла системная ошибка"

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