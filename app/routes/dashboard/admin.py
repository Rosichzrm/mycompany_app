# app\routes\dashboard\admin.py
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменных пакетов v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import Employee, UserRole
from app.services import DashboardMetricsService

router = APIRouter(prefix="/dashboard", tags=["Admin Dashboard"])


@router.get("/admin", response_class=HTMLResponse)
async def get_admin_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Главная аналитическая панель для SUPER_ADMIN"""
    metrics_service = DashboardMetricsService(db)
    
    # Сбор общих метрик виджетов и приказов инвентаризации
    metrics = await metrics_service.get_common_metrics(user)

    # Получение обогащенных заявок на ликвидацию складов со стоимостью ТМЦ
    tasks = await metrics_service.get_enriched_tasks(status_filter="pending")
    
    return templates.TemplateResponse(
        request=request,
        name="dashboard/admin_main.html",
        context={
            "request": request, 
            "tasks": tasks,
            "current_user": user,
            **metrics  # Раскрываем словарь метрик в контекст Jinja2
        }
    )