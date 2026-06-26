import pytest
from datetime import datetime, timezone
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
import io
import pandas as pd

from main import app
from app.models.warehouse import Warehouse, Material, Stock, MaterialTransaction
from app.models.company import Employee, UserRole
from app.core.security import get_current_user

@pytest.mark.asyncio
async def test_export_monthly_report_success(client: AsyncClient, db_session: AsyncSession):
    """Тест формирования оборотно-сальдовой ведомости за Май 2026 года"""
    
    # 1. Создаем физический склад в пустой тестовой БД
    warehouse = Warehouse(name="Центральный склад теста")
    db_session.add(warehouse)
    await db_session.commit()

    # 2. Создаем материал
    material = Material(name="Тестовый кабель", unit="метр")
    db_session.add(material)
    await db_session.commit()

    # 3. Создаем запись остатка на созданном складе
    stock = Stock(warehouse_id=warehouse.id, material_id=material.id, amount=15.0)
    db_session.add(stock)

    # 4. Добавляем историю транзакций мая и июня с корректными внешними ключами
    t1 = MaterialTransaction(
        material_id=material.id, warehouse_id=warehouse.id, type="arrival", quantity=10.0,
        created_at=datetime(2026, 5, 10, 10, 0, tzinfo=timezone.utc)
    )
    t2 = MaterialTransaction(
        material_id=material.id, warehouse_id=warehouse.id, type="write_off", quantity=3.0,
        created_at=datetime(2026, 5, 15, 14, 0, tzinfo=timezone.utc)
    )
    t3 = MaterialTransaction(
        material_id=material.id, warehouse_id=warehouse.id, type="arrival", quantity=2.0,
        created_at=datetime(2026, 6, 2, 11, 0, tzinfo=timezone.utc)
    )
    db_session.add_all([t1, t2, t3])
    
    # Фиксируем всё в Postgres перед вызовом API
    await db_session.commit()

    # НАСТРОЙКА АВТОРИЗАЦИИ (БУХГАЛТЕР)
    async def _accountant_user_override():
         return Employee(id=10, first_name="Анна", last_name="Петрова", role=UserRole.ACCOUNTANT)
    
    app.dependency_overrides[get_current_user] = _accountant_user_override

    # ВЫПОЛНЕНИЕ ЗАПРОСА К API
    response = await client.get("/reports/monthly-stock?year=2026&month=5")
    app.dependency_overrides.clear()

    # ПРОВЕРКА ОТВЕТА
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    
    # Анализируем Excel файл через Pandas
    excel_stream = io.BytesIO(response.content)
    df = pd.read_excel(excel_stream, sheet_name="ОСВ ТМЦ")
    
    # Находим именно нашу строчку по ID сгенерированного материала
    df_filtered = df[df["ID ТМЦ"] == material.id]
    assert len(df_filtered) == 1
    row = df_filtered.iloc[0]
    
    # Проверяем математику отчета
    assert row["Наименование ТМЦ"] == "Тестовый кабель"
    assert float(row["Остаток на начало периода"]) == 6.0
    assert float(row["Поступило (Приход)"]) == 10.0
    assert float(row["Списано (Расход)"]) == 3.0
    assert float(row["Остаток на конец периода"]) == 13.0


@pytest.mark.asyncio
async def test_export_monthly_report_forbidden_for_worker(client: AsyncClient):
    """Проверка блокировки доступа к финансовому отчету для обычных рабочих"""
    async def _worker_user_override():
        return Employee(id=11, first_name="Вася", last_name="Пупкин", role=UserRole.CLERK)
    
    app.dependency_overrides[get_current_user] = _worker_user_override

    response = await client.get("/reports/monthly-stock?year=2026&month=5")
    app.dependency_overrides.clear()

    # Обычный рабочий должен получить ошибку доступа 403 Forbidden
    assert response.status_code == 403
    assert response.json()["detail"] == "У вас недостаточно прав"