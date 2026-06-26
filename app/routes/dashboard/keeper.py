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
from app.models.warehouse import Material
from app.models.inventory import InventorySession, InventoryOrder
from app.models.dashboard import DashboardWidget
from app.services.dashboard import DashboardMetricsService

router = APIRouter(prefix="/dashboard", tags=["Keeper Dashboard"])

@router.get("/keeper", response_class=HTMLResponse)
async def get_keeper_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.WAREHOUSE_KEEPER]))
):
    # 1. Запрашиваем сводные общие метрики
    metrics_service = DashboardMetricsService(db)
    metrics = await metrics_service.get_common_metrics(user)
    
    # 2. Специфичный только для кладовщика счетчик критических остатков
    stmt_alert = select(func.count(func.distinct(Stock.material_id))).join(Material, Stock.material_id == Material.id).where(Stock.amount < Material.min_stock)
    critical_stock_count = (await db.execute(stmt_alert)).scalar() or 0
    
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
            **metrics  # Распаковываем общие метрики одной командой
        }
    )