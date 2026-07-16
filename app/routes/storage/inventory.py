# app\routes\storage\inventory.py
import re
from typing import Any, Sequence
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, Form
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменных пакетов
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user
from app.models import Employee, AuditLog, InventorySession
from app.repositories import InventoryRepository, WarehouseRepository, InventoryOrderRepository
from app.services import InventoryService

router = APIRouter(prefix="/inventory", tags=["Инвентаризация ТМЦ"])


# Вспомогательные Pydantic-схемы для валидации входящего тела запроса (DTO)
class CreateInventoryRequest(BaseModel):
    warehouse_id: int
    commission_ids: list[int]


class UpdateFactRequest(BaseModel):
    items_fact: dict[int, float]  # Маппинг {material_id: количество_по_факту}


@router.get("", response_class=HTMLResponse)
async def list_inventories_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Открытие главной страницы инвентаризационных ведомостей через доменные репозитории"""
    inventory_repo = InventoryRepository(db)
    warehouse_repo = WarehouseRepository(db)
    order_repo = InventoryOrderRepository(db)  # Предполагаем наличие репозитория для приказов

    # ОПТИМИЗАЦИЯ v2.0: Извлекаем списки через готовые методы репозиториев без сырого SQL
    sessions = await inventory_repo.get_all()
    warehouses = await warehouse_repo.get_all_active_warehouses()
    active_orders = await order_repo.get_all_active_orders()

    return templates.TemplateResponse(
        request=request,
        name="storage/inventory_list.html",
        context={
            "request": request,
            "sessions": sessions,
            "warehouses": warehouses,
            "active_orders": active_orders,
            "user": current_user
        }
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_inventory_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Универсальная инициализация инвентаризации (Поддержка JSON и Form данных HTMX)"""
    try:
        content_type = request.headers.get("content-type", "")

        if "application/json" in content_type:
            data = await request.json()
            warehouse_id = int(data.get("warehouse_id"))
            commission_ids = data.get("commission_ids", [])
        else:
            form_data = await request.form()
            warehouse_id = int(form_data.get("warehouse_id"))
            raw_commissions = form_data.get("commission_ids", "")

            try:
                commission_ids = [int(x.strip()) for x in raw_commissions.split(",") if x.strip()]
            except ValueError:
                return templates.TemplateResponse(
                    request=request,
                    name="partials/error_message.html",
                    context={"request": request, "message": "ID комиссий должны быть числами через запятую!"},
                    headers={"HX-Retarget": "#inventory-error-container"}
                )

        # Вызываем нашу бизнес-логику в сервисе (ФИКС: ЛогINIT и коммит перенесены внутрь сервиса!)
        inventory_service = InventoryService(db)
        session = await inventory_service.create_inventory_session(
            warehouse_id=warehouse_id,
            creator_id=current_user.id,
            commission_ids=commission_ids
        )

        # Разделение ответа: для браузера отдаем HTMX-верстку, для тестов — JSON
        if request.headers.get("HX-Request"):
            return templates.TemplateResponse(
                request=request,
                name="inventory/inventory_row.html",
                context={"request": request, "session": session},
                headers={"HX-Trigger": "removeEmptyRow"}
            )

        return JSONResponse(
            status_code=status.HTTP_201_CREATED,
            content={"id": session.id, "warehouse_id": session.warehouse_id, "status": session.status}
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
        
@router.patch("/{session_id}/fact", status_code=status.HTTP_200_OK)
async def fill_inventory_fact(
    session_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Корректировка фактических остатков кладовщиком (HTMX + Pytest совместимый)"""
    repo = InventoryRepository(db)
    items_fact = {}
    content_type = request.headers.get("content-type", "")

    # А. Если данные пришли в JSON (от автотестов pytest)
    if "application/json" in content_type:
        body_data = await request.json()
        raw_dict = body_data.get("items_fact", body_data)
        items_fact = {int(k): float(v) for k, v in raw_dict.items() if v is not None and v != ""}

    # Б. Если кликнул кладовщик в браузере (HTMX прислал form-data)
    else:
        form_data = await request.form()
        for key, value in form_data.items():
            if value is None or value.strip() == "":
                continue
            match = re.match(r"items_fact\[(\d+)\]", key)
            if match:
                material_id = int(match.group(1))
                items_fact[material_id] = float(value)

    if items_fact:
        # ФИКС: Делегируем пакетное обновление репозиторию, коммит транзакции контролирует сессия
        await repo.update_items_factual_quantity(session_id=session_id, items_fact=items_fact)
        await db.commit()

    if request.headers.get("HX-Request"):
        return Response(status_code=status.HTTP_200_OK)

    return {"status": "success", "message": "Фактические остатки успешно обновлены"}


@router.post("/{session_id}/sign", status_code=status.HTTP_200_OK)
async def sign_inventory_document(
    session_id: int,
    current_user: Employee = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Фиксация электронной подписи ведомости членом комиссии"""
    inventory_service = InventoryService(db)

    # Сервис сам проверит статус сессии, наличие человека в комиссии и выполнит коммит подписи
    await inventory_service.sign_inventory_document(session_id=session_id, employee_id=current_user.id)
    return {"status": "success", "message": "Ваша подпись успешно зафиксирована"}


@router.post("/{session_id}/complete", status_code=status.HTTP_200_OK)
async def complete_and_apply_inventory(
    session_id: int,
    current_user: Employee = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Окончательное проведение инвентаризации (Расчет излишков/недостач, корректировка остатков)"""
    inventory_service = InventoryService(db)

    # Сервис проверяет сбор подписей, блокирует строки склада и списывает/приходует ТМЦ одной транзакцией
    await inventory_service.complete_and_apply_inventory(session_id=session_id, actor_id=current_user.id)
    return {"status": "success", "message": "Инвентаризация успешно проведена, остатки на складе скорректированы"}


@router.get("/{session_id}/sheet", response_class=HTMLResponse)
async def get_inventory_sheet(
    session_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Открытие интерактивного бланка внесения факта ТМЦ"""
    inventory_repo = InventoryRepository(db)
    
    # ОПТИМИЗАЦИЯ v2.0: Заменяем сырой SQL-запрос с joinedload на наш оптимизированный метод репозитория
    session = await inventory_repo.get_session_with_relations(session_id)

    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Ведомость не найдена")

    return templates.TemplateResponse(
        request=request,
        name="storage/inventory_sheet.html",
        context={"request": request, "session": session, "user": current_user}
    )