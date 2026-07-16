# app\routes\dashboard\accountant.py
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменных пакетов v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import Employee, UserRole
from app.services import DashboardMetricsService

router = APIRouter(prefix="/dashboard", tags=["Accountant Dashboard"])


@router.get("/accountant", response_class=HTMLResponse)
async def get_accountant_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.ACCOUNTANT]))
):
    """Главная аналитическая панель для ACCOUNTANT (Бухгалтерия)"""
    metrics_service = DashboardMetricsService(db)
    
    # Сбор общих метрик виджетов, доступов и балансов
    metrics = await metrics_service.get_common_metrics(user)

    # Получение обогащенных заявок на ликвидацию складов для финансового контроля
    tasks = await metrics_service.get_enriched_tasks(status_filter="pending")
    
    return templates.TemplateResponse(
        request=request,
        name="dashboard/accountant_main.html",
        context={
            "request": request, 
            "tasks": tasks,
            "current_user": user,
            **metrics
        }
    )