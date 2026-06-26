import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from main import app
from app.models.company import Employee, UserRole, Department
from app.models.dashboard import DashboardWidget
from app.core.security import get_current_user

@pytest.mark.asyncio
async def test_dashboard_dynamic_construction_lifecycle(client: AsyncClient, db_session: AsyncSession):
    # 1. Подготовка структуры департамента
    dept = Department(name="IT", description="IT")
    db_session.add(dept)
    await db_session.commit()

    # 2. Создаем Администратора и Кладовщика
    admin = Employee(username="admin", role=UserRole.ADMIN, department_id=dept.id, is_active=True, email="a@a.ru", hashed_password="1")
    keeper = Employee(username="keeper", role=UserRole.WAREHOUSE_KEEPER, department_id=dept.id, is_active=True, email="k@k.ru", hashed_password="1")
    db_session.add_all([admin, keeper])
    await db_session.commit()

    # Сохраняем ID для переопределения зависимостей
    admin_id = admin.id
    keeper_id = keeper.id

    # === ШАГ 1: АДМИНИСТРАТОР НАСТРАИВАЕТ БЛОКИ ДЛЯ КЛАДОВЩИКА ===
    async def _admin_user_override():
         return Employee(id=admin_id, role=UserRole.ADMIN)
    app.dependency_overrides[get_current_user] = _admin_user_override

    config_payload = [
        {"widget_key": "active_inventories", "is_active": True, "sort_order": 1},
        {"widget_key": "min_stock_alerts", "is_active": True, "sort_order": 2},
        {"widget_key": "recent_transactions", "is_active": False, "sort_order": 3} # Отключенный блок
    ]

    response_manage = await client.put(f"/dashboard/manage/WAREHOUSE_KEEPER", json=config_payload)
    assert response_manage.status_code == 200
    assert response_manage.json()["status"] == "success"

    # === ШАГ 2: КЛАДОВЩИК ЗАХОДИТ НА СВОЮ ГЛАВНУЮ СТРАНИЦУ ===
    async def _keeper_user_override():
         return Employee(id=keeper_id, role=UserRole.WAREHOUSE_KEEPER)
    app.dependency_overrides[get_current_user] = _keeper_user_override

    response_dashboard = await client.get("/dashboard/")
    assert response_dashboard.status_code == 200
    
    data = response_dashboard.json()
    assert data["role"] == "WAREHOUSE_KEEPER"
    # Должно вернуться ровно 2 блока, так как третий выключен (is_active=False)
    assert len(data["widgets"]) == 2
    assert data["widgets"][0]["widget_key"] == "active_inventories"
    assert data["widgets"][1]["widget_key"] == "min_stock_alerts"

    # === ШАГ 3: ЗАЩИТА ПРАВ (КЛАДОВЩИК ПЫТАЕТСЯ СТАТЬ АДМИНОМ) ===
    # Кладовщик пытается сам себе включить третий блок
    bad_payload = [{"widget_key": "recent_transactions", "is_active": True, "sort_order": 1}]
    response_forbidden = await client.put(f"/dashboard/manage/WAREHOUSE_KEEPER", json=bad_payload)
    assert response_forbidden.status_code == 403
    
    app.dependency_overrides.clear()