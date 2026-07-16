# app\services\system\dashboard.py
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, Any, Sequence
from app.repositories import DashboardRepository
from app.models import Employee, WarehouseDeleteRequest

class DashboardMetricsService:
    def __init__(self, db: AsyncSession):
        self.repo = DashboardRepository(db)

    async def get_common_metrics(self, user: Employee) -> dict[str, Any]:
        """Собирает и вычисляет общие метрики и статусы виджетов для контекста шаблонов"""
        db_widgets = await self.repo.get_active_widgets()
        my_active_orders = await self.repo.get_user_inventory_orders(user.id)
        active_inventories_count = await self.repo.get_active_inventories_count()

        # Логика расчета доступности виджетов по ролям (Бизнес-логика)
        role_key = user.role.value if hasattr(user.role, 'value') else str(user.role)
        widget_status = {w.widget_key: role_key in w.placement for w in db_widgets}
        show_report_block = widget_status.get("monthly_report_block", False)

        # Возвращаем готовый структурированный словарь базовых метрик
        return {
            "db_widgets": db_widgets,
            "widget_status": widget_status,
            "show_report_block": show_report_block,
            "my_active_orders": my_active_orders,
            "active_inventories_count": active_inventories_count
        }

    async def get_enriched_tasks(
        self, 
        status_filter: str | list[str], 
        requester_id: Optional[int] = None
    ) -> Sequence[WarehouseDeleteRequest]:
        """Обрабатывает и обогащает заявки данными остатков ТМЦ, полученными из репозитория"""
        raw_rows = await self.repo.get_raw_enriched_tasks(status_filter, requester_id)
        enriched_tasks = []

        for row in raw_rows:
            task = row[0]  # Вытаскиваем сам объект WarehouseDeleteRequest
            
            # Защитная логика: если это заявка на открытие НОВОГО склада, обнуляем ТМЦ
            if task.document_type == "NEW_WAREHOUSE":
                task.total_qty = 0.0
                task.total_sum = 0.0
            else:
                # Для ликвидаций берем агрегированные данные из репозитория
                task.total_qty = row[1] or 0.0
                task.total_sum = row[2] or 0.0
                
            enriched_tasks.append(task)

        return enriched_tasks