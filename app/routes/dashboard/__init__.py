from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse, HTMLResponse
from app.core.security import get_current_user
from app.models.company import Employee, UserRole
from app.core.database import get_db

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])

@router.get("", response_class=RedirectResponse)
async def route_to_role_dashboard(current_user: Employee = Depends(get_current_user)):
    """Главный диспетчер: определяет роль и делает редирект на нужный роут"""
    
    if current_user.role == UserRole.SUPER_ADMIN:
        return RedirectResponse(url="/dashboard/admin", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.ACCOUNTANT:
        return RedirectResponse(url="/dashboard/accountant", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.WAREHOUSE_KEEPER:
        return RedirectResponse(url="/dashboard/keeper", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.CLERK:
        return RedirectResponse(url="/dashboard/clerk", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.SUPPLY_OFFICER:
        return RedirectResponse(url="/materials", status_code=status.HTTP_303_SEE_OTHER)
        
    else:
        return RedirectResponse(url="/pto/tasks", status_code=status.HTTP_303_SEE_OTHER)

# =========================================================================
# ЭНДПОИНТ КОТОРЫЙ САМ АВТОМАТИЧЕСКИЙ ЗАПРАШИВАЕТ СПИСОК ЗАДАЧ
# =========================================================================
        
@router.get("/tasks/refresh", response_class=HTMLResponse)
async def refresh_task_center(request: Request, db: AsyncSession = Depends(get_db), current_user = Depends(get_current_user)):
    metrics_service = DashboardMetricsService(db)
    
    # Репозиторий теперь сам идеально разрулит потоки данных на основе роли одной строкой
    if current_user.role in [UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]:
        tasks = await metrics_service.get_enriched_tasks(status_filter="pending")
    else:
        tasks = await metrics_service.get_enriched_tasks(status_filter=["pending", "rejected"], requester_id=current_user.id)
        
    return templates.TemplateResponse(
        request=request, name="partials/task_center_list.html",
        context={"request": request, "tasks": tasks, "current_user": current_user}
    )