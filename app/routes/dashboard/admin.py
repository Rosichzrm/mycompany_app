from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text
from sqlalchemy.orm import joinedload, selectinload

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models.company import Employee, UserRole
from app.models.warehouse import WarehouseDeleteRequest, Warehouse, Stock
from app.models.inventory import InventorySession, InventoryOrder
from app.models.dashboard import DashboardWidget # Убедитесь в правильности импорта модели виджетов 
from app.services.dashboard import DashboardMetricsService

router = APIRouter(prefix="/dashboard", tags=["Admin Dashboard"])

@router.get("/admin", response_class=HTMLResponse)
async def get_admin_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    # 1. ЗАПРАШИВАЕМ ВСЕ СВОДНЫЕ МЕТРИКИ ОДНОЙ СТРОКОЙ
    metrics_service = DashboardMetricsService(db)
    metrics = await metrics_service.get_common_metrics(user)

    tasks = await metrics_service.get_enriched_tasks(status_filter="pending")
    
    return templates.TemplateResponse(
        request=request,
        name="dashboard/admin_main.html",
        context={
            "request": request, 
            "tasks": tasks,
            "current_user": user,
            **metrics
        }
    )