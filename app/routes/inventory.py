import re
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response, Form
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload
from typing import List, Dict
from pydantic import BaseModel
import json


from app.core.database import get_db
from app.core.security import get_current_user 
from app.repositories.inventory import InventoryRepository
from app.schemas.inventory import InventorySessionResponse
from app.models.company import Employee
from app.services.inventory import InventoryService
from app.core.templates import templates
from app.models.audit import AuditLog
from app.models.inventory import InventorySession, InventoryItem, InventoryOrder
from app.models.warehouse import Warehouse

router = APIRouter(prefix="/inventory", tags=["Инвентаризация ТМЦ"])

# Вспомогательные Pydantic-схемы для валидации входящего тела запроса
class CreateInventoryRequest(BaseModel):
    warehouse_id: int
    commission_ids: List[int]

class UpdateFactRequest(BaseModel):
    items_fact: Dict[int, float]  # Маппинг {material_id: количество_по_факту}

@router.get("", response_class=HTMLResponse)
async def list_inventories_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)  # Защищаем роут авторизацией
):
    """Открытие главной страницы инвентаризационных ведомостей"""

    # Вытаскиваем все сессии инвентаризации из PostgreSQL 17
    stmt = select(InventorySession).order_by(InventorySession.id.desc())
    res = await db.execute(stmt)
    sessions = res.scalars().all()

    # Вытаскиваем склады для формы создания новой ведомости
    wh_res = await db.execute(select(Warehouse).order_by(Warehouse.name))
    warehouses = wh_res.scalars().all()

    # ВЫТАСКИВАЕМ АКТИВНЫЕ ПРИКАЗЫ ДЛЯ ВЫПАДАЮЩЕГО СПИСКА
    orders_res = await db.execute(
        select(InventoryOrder).where(InventoryOrder.is_active == True).order_by(InventoryOrder.order_date.desc())
    )
    active_orders = orders_res.scalars().all()
    
    # Рендерим страницу (передаем user, чтобы base.html не ругался)
    return templates.TemplateResponse(
        request=request,
        name="inventory/inventory_list.html",  # Укажите имя вашего HTML-файла ведомостей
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
    """1. Универсальная инициализация инвентаризации (Поддержка JSON и Form данных)"""
    try:
        # Проверяем Content-Type запроса
        content_type = request.headers.get("content-type", "")
        
        if "application/json" in content_type:
            # А. Если данные пришли в JSON (от автотестов pytest)
            data = await request.json()
            warehouse_id = int(data.get("warehouse_id"))
            commission_ids = data.get("commission_ids", [])
            
        else:
            # Б. Если данные пришли из HTML-формы (через HTMX как form-data)
            form_data = await request.form()
            warehouse_id = int(form_data.get("warehouse_id"))
            raw_commissions = form_data.get("commission_ids", "")
            
            # Безопасно разбираем строку "1, 2" в список чисел
            try:
                commission_ids = [int(x.strip()) for x in raw_commissions.split(",") if x.strip()]
            except ValueError:
                return templates.TemplateResponse(
                    request=request,
                    name="partials/error_message.html",
                    context={"request": request, "message": "ID комиссий должны быть числами через запятую!"},
                    headers={"HX-Retarget": "#inventory-error-container"}
                )

        # Вызываем нашу бизнес-логику в сервисе
        inventory_service = InventoryService(db)
        session = await inventory_service.create_inventory_session(
            warehouse_id=warehouse_id,
            creator_id=current_user.id,
            commission_ids=commission_ids
        )
        
        # Фиксируем действие кладовщика в СУБД PostgreSQL 17
        log_entry = AuditLog(
            user_id=current_user.id,
            operator_fio=f"{current_user.last_name} {current_user.first_name}",
            operator_role=current_user.role_display,  # Наше свойство должности
            action="INIT_INVENTORY",
            details=f"Запущена инвентаризация ведомости №{session.id} на складе ID {warehouse_id}. Блокировка остатков книги."
        )
        db.add(log_entry)
        await db.commit()  # Фиксируем ведомость и лог одновременно одной транзакцией
        
        # Разделение ответа: для браузера отдаем верстку, для тестов — JSON
        if request.headers.get("HX-Request"):
            return templates.TemplateResponse(
                request=request,
                name="inventory/inventory_row.html",
                context={"request": request, "session": session},
                headers={"HX-Trigger": "removeEmptyRow"}
            )
            
        return JSONResponse(
            status_code=201, 
            content={"id": session.id, "warehouse_id": session.warehouse_id, "status": session.status}
        )

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/{session_id}/fact", status_code=status.HTTP_200_OK)
async def fill_inventory_fact(
    session_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """2. Внесение/корректировка фактических остатков кладовщиком (HTMX + Pytest совместимый)"""
    repo = InventoryRepository(db)
    items_fact = {}

    content_type = request.headers.get("content-type", "")

    # А. Если данные пришли в JSON (от автотестов pytest)
    if "application/json" in content_type:
        body_data = await request.json()
        # Извлекаем внутренний словарь, берем "items_fact", если он обернут в схему
        raw_dict = body_data.get("items_fact", body_data)
        items_fact = {int(k): float(v) for k, v in raw_dict.items() if v is not None and v != ""}

    # Б. Если кликнул кладовщик в браузере (HTMX прислал form-data)
    else:
        form_data = await request.form()
        for key, value in form_data.items():
            if value is None or value.strip() == "":
                continue
            # Регулярным выражением вытаскиваем ID материала из строки "items_fact[15]"
            match = re.match(r"items_fact\[(\d+)\]", key)
            if match:
                material_id = int(match.group(1))
                items_fact[material_id] = float(value)

    if items_fact:
        # Передаем распарсенный словарь в ваш репозиторий
        await repo.update_items_factual_quantity(session_id=session_id, items_fact=items_fact)
        await db.commit()

    # Если запрос шел от HTMX, возвращаем пустой успешный статус 200 (инпут не будет ругаться)
    if request.headers.get("HX-Request"):
        return Response(status_code=200)

    return {"status": "success", "message": "Фактические остатки успешно обновлены"}


@router.post("/{session_id}/sign", status_code=status.HTTP_200_OK)
async def sign_inventory_document(
    session_id: int,
    current_user: Employee = Depends(get_current_user),  # Извлекаем подписанта из JWT куки
    db: AsyncSession = Depends(get_db)
):
    """3. Фиксация электронной подписи ведомости членом комиссии"""
    inventory_service = InventoryService(db)
    
    # Сервис сам проверит статус сессии, наличие человека в комиссии и выполнит коммит подписи
    await inventory_service.sign_inventory_document(session_id=session_id, employee_id=current_user.id)
    return {"status": "success", "message": "Ваша подпись успешно зафиксирована"}


@router.post("/{session_id}/complete", status_code=status.HTTP_200_OK)
async def complete_and_apply_inventory(
    session_id: int,
    current_user: Employee = Depends(get_current_user),  # Оператор системы, проводящий ведомость
    db: AsyncSession = Depends(get_db)
):
    """4. Окончательное проведение инвентаризации (Расчет излишков/недостач, корректировка остатков склада ТМЦ и Аудит)"""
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

    # Загружаем сессию со всеми замороженными строками ТМЦ
    stmt = (
        select(InventorySession)
        .where(InventorySession.id == session_id)
        .options(
            joinedload(InventorySession.warehouse),
            joinedload(InventorySession.items).joinedload(InventoryItem.material)
        )
    )
    res = await db.execute(stmt)
    
    # ИСПРАВЛЕНО: Добавляем .unique() перед извлечением записи
    session = res.unique().scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Ведомость не найдена")

    return templates.TemplateResponse(
        request=request,
        name="inventory/inventory_sheet.html",
        context={"request": request, "session": session, "user": current_user}
    )