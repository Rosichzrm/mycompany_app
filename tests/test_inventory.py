import pytest
from httpx import AsyncClient
from sqlalchemy import select
from app.models.company import UserRole, Employee
from app.models.warehouse import Warehouse, Material, Stock, InventorySession

@pytest.mark.asyncio
async def test_full_inventory_lifecycle(client: AsyncClient, db_session):
    # -------------------------------------------------------------------------
    # ШАГ 1: Подготовка тестовых данных в СУБД PostgreSQL 17
    # -------------------------------------------------------------------------
    # Создаем склад и тестовый материал с остатком
    warehouse = Warehouse(name="Тестовый Склад")
    material = Material(name="Кабель силовой", unit="м")
    db_session.add_all([warehouse, material])
    await db_session.commit()
    await db_session.refresh(warehouse)
    await db_session.refresh(material)

    stock = Stock(warehouse_id=warehouse.id, material_id=material.id, amount=100.0)
    
    # Создаем пользователей: Председатель и Член комиссии (Кладовщик)
    keeper = Employee(
        username="keeper_test", 
        first_name="Иван", 
        last_name="Токарев", 
        role=UserRole.WAREHOUSE_KEEPER,
        is_active=True
    )
    db_session.add_all([stock, keeper])
    await db_session.commit()
    await db_session.refresh(keeper)

    # -------------------------------------------------------------------------
    # ШАГ 2: Авторизация (Симуляция сессии)
    # -------------------------------------------------------------------------
    # Передаем тестовые заголовки. 
    # Убедитесь, что в conftest.py подменена get_current_user для возврата нашего keeper
    auth_headers = {"Authorization": "Bearer test_token_for_keeper"} 

    # -------------------------------------------------------------------------
    # ШАГ 3: Инициализация сессии инвентаризации (POST /inventory/)
    # -------------------------------------------------------------------------
    # Передаем структуру, строго соответствующую CreateInventoryRequest
    response = await client.post(
        "/inventory/", 
        json={
            "warehouse_id": warehouse.id,
            "commission_ids": [keeper.id]  # Кладовщик сам входит в комиссию пересчета
        }, 
        headers=auth_headers
    )
    assert response.status_code == 201  # В роутере зашит статус status.HTTP_201_CREATED
    
    # Проверяем запись в базе через db_session
    inv_session_res = await db_session.execute(
        select(InventorySession).where(InventorySession.warehouse_id == warehouse.id)
    )
    inv_session = inv_session_res.scalar_one()
    assert inv_session.status == "active"

    # -------------------------------------------------------------------------
    # ШАГ 4: Внесение фактических данных (PATCH /inventory/{id}/fact)
    # -------------------------------------------------------------------------
    # Передаем структуру, строго соответствующую UpdateFactRequest {material_id: количество}
    response = await client.patch(
        f"/inventory/{inv_session.id}/fact",
        json={
            "items_fact": {
                str(material.id): 95.0  # JSON ключи всегда строки, FastAPI автоматически распарсит в int
            }
        },
        headers=auth_headers
    )
    assert response.status_code == 200

    # -------------------------------------------------------------------------
    # ШАГ 5: Попытка проведения без подписей (Ожидаем ошибку)
    # -------------------------------------------------------------------------
    # Сервер должен вернуть ошибку (например, 400 Bad Request), так как подпись комиссии пуста
    response = await client.post(
        f"/inventory/{inv_session.id}/complete", 
        headers=auth_headers
    )
    assert response.status_code == 400  

    # -------------------------------------------------------------------------
    # ШАГ 6: Фиксация электронной подписи (POST /inventory/{id}/sign)
    # -------------------------------------------------------------------------
    # Кладовщик подписывает ведомость (токен авторизации сам укажет бэкенду, кто подписывает)
    response = await client.post(
        f"/inventory/{inv_session.id}/sign",
        headers=auth_headers
    )
    assert response.status_code == 200
    assert response.json()["status"] == "success"

    # -------------------------------------------------------------------------
    # ШАГ 7: Окончательное проведение и проведение проводок (POST /inventory/{id}/complete)
    # -------------------------------------------------------------------------
    # Подписи собраны, закрываем и пересчитываем остатки
    response = await client.post(
        f"/inventory/{inv_session.id}/complete", 
        headers=auth_headers
    )
    assert response.status_code == 200

    # -------------------------------------------------------------------------
    # ШАГ 8: Верификация в СУБД PostgreSQL 17 (Бизнес-Анализ результатов)
    # -------------------------------------------------------------------------
    # 1. Проверяем статус сессии инвентаризации в базе
    await db_session.refresh(inv_session)
    assert inv_session.status == "completed"

    # 2. Проверяем, что реальные остатки ТМЦ на складе скорректировались под факт (95.0)
    stock_res = await db_session.execute(
        select(Stock).where(Stock.warehouse_id == warehouse.id, Stock.material_id == material.id)
    )
    updated_stock = stock_res.scalar_one()
    
    # Бизнес-анализ: Было 100, факт 95 -> СУБД должна хранить ровно 95 метров
    assert updated_stock.amount == 95.0