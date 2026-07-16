# app\routes\dashboard\keeper.py
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменных пакетов v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import Employee, UserRole
from app.services import DashboardMetricsService

router = APIRouter(prefix="/dashboard", tags=["Keeper Dashboard"])


@router.get("/keeper", response_class=HTMLResponse)
async def get_keeper_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.WAREHOUSE_KEEPER]))
):
    """Главная аналитическая панель для WAREHOUSE_KEEPER (Кладовщик)"""
    metrics_service = DashboardMetricsService(db)
    
    # 1. Запрашиваем сводные общие метрики виджетов из сервиса
    metrics = await metrics_service.get_common_metrics(user)
    
    # 2. ФИКС: Безопасный вызов подсчета критических остатков без сырого SQL в роутере
    critical_stock_count = await metrics_service.get_critical_stock_count()
    
    # 3. Получаем только заявки текущего кладовщика с историей статусов
    tasks = await metrics_service.get_enriched_tasks(
        status_filter=["pending", "rejected", "approved"], 
        requester_id=user.id
    )
    
    return templates.TemplateResponse(
        request=request,
        name="dashboard/keeper_main.html",
        context={
            "request": request,
            "current_user": user,
            "tasks": tasks,
            "critical_stock_count": critical_stock_count,
            **metrics  # Распаковываем общие метрики в контекст Jinja2
        }
    )