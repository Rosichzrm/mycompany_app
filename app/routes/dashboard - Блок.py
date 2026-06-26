import sqlalchemy as sa
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, select, or_, cast, String, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload, joinedload
from typing import List

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user
from app.models.company import Employee, UserRole
from app.models.dashboard import DashboardWidget
from app.models.warehouse import Material, Stock, WarehouseDeleteRequest, Warehouse
from app.models.inventory import InventorySession, InventoryItem, InventoryOrder

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("", response_class=HTMLResponse)
async def get_main_dashboard(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Единая главная страница (Центр задач) с динамической проверкой виджетов"""

    # 1. Извлекаем ВСЕ виджеты из базы данных, чтобы проверить доступность блоков
    stmt_widgets = select(DashboardWidget)
    res_widgets = await db.execute(stmt_widgets)
    widgets = res_widgets.scalars().all()

    # Сборка словаря доступности виджетов для текущей роли пользователя
    widget_status = {}
    for w in widgets:
        # Проверяем, активен ли виджет и входит ли строковое значение роли в allowed_roles
        widget_status[w.widget_key] = w.is_active and (user.role.value in w.allowed_roles)

    # Сохраняем переменную для обратной совместимости со старыми шаблонами (если они её используют)
    show_report_block = widget_status.get("monthly_report_block", False)

    # 2. Обработка ролей с выводом Центра Задач (Администратор и Бухгалтер)
    if user.role in [UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]:
        stmt = (
            select(WarehouseDeleteRequest)
            .options(
                selectinload(WarehouseDeleteRequest.warehouse), 
                joinedload(WarehouseDeleteRequest.requester)
            )
            .where(WarehouseDeleteRequest.status == "pending")
            .order_by(WarehouseDeleteRequest.created_at.desc())
        )
        res = await db.execute(stmt)
        tasks = res.scalars().all()
        
        # 2. Динамически обогащаем каждую заявку агрегированными данными остатков
        for task in tasks:
            # Считаем общее количество позиций и суммарную стоимость (количество * цена ТМЦ)
            # Предполагается, что в Stock есть amount, а цена может быть в Stock или Material. 
            # Если цена в Material, нужен join(Material), например: func.sum(Stock.amount * Material.price)
            stock_stmt = (
                select(
                    func.sum(Stock.amount).label("total_qty"),
                    func.sum(Stock.amount * 150.0).label("total_sum") # Замените 150.0 на вашу формулу цены/себестоимости
                )
                .where(Stock.warehouse_id == task.warehouse_id)
            )
            stock_res = await db.execute(stock_stmt)
            stock_data = stock_res.first()
            
            # Записываем прямо в объект (виртуальные атрибуты для Jinja2)
            task.total_qty = stock_data.total_qty or 0.0
            task.total_sum = stock_data.total_sum or 0.0
        
        inv_count_res = await db.execute(
            select(func.count(InventorySession.id)).where(InventorySession.status == "active")
        )
        active_inventories_count = inv_count_res.scalar() or 0
        
        template_name = (
            "dashboard/admin_main.html" 
            if user.role == UserRole.SUPER_ADMIN 
            else "dashboard/accountant_main.html"
        )
        
        return templates.TemplateResponse(
            request=request,
            name=template_name,
            context={
                "request": request, 
                "user": user, 
                "tasks": tasks,
                "show_report_block": show_report_block,
                "active_inventories_count": active_inventories_count,
                "widget_status": widget_status  # Передаем словарь в HTML
            }
        )

    # 3. Главная страница Кладовщика (с выводом Центра Задач, динамических виджетов с реальными данными)
    elif user.role == UserRole.WAREHOUSE_KEEPER:
        # вывод Центра Задач
        smrt_warehouse = (
                select(WarehouseDeleteRequest)
                .where(
                    WarehouseDeleteRequest.requester_id == user.id,
                    WarehouseDeleteRequest.status.in_(["pending", "rejected"])
                )
                .options(
                    joinedload(WarehouseDeleteRequest.warehouse), 
                    joinedload(WarehouseDeleteRequest.requester))
            )
            
        res = await db.execute(smrt_warehouse)
        pending_tasks = res.scalars().all()
        
        # А. Считаем количество черновиков инвентаризаций в системе
        stmt_inv = select(sa.func.count(InventorySession.id)).where(InventorySession.status == "draft")
        res_inv = await db.execute(stmt_inv)
        active_inventories_count = res_inv.scalar_one_or_none() or 0

        # Б. Считаем позиции ТМЦ, которые упали ниже минимального остатка (min_stock)
        # Подставьте ваши точные названия моделей и полей, если они отличаются
        stmt_alert = (
            select(sa.func.count(sa.distinct(Stock.material_id)))
            .join(Material, Stock.material_id == Material.id)
            .where(Stock.amount < Material.min_stock)
        )
        res_alert = await db.execute(stmt_alert)
        critical_stock_count = res_alert.scalar_one_or_none() or 0

        return templates.TemplateResponse(
            request=request,
            name="dashboard/keeper_main.html",
            context={
                "request": request,
                "user": user,
                "widget_status": widget_status,
                "active_inventories_count": active_inventories_count,
                "critical_stock_count": critical_stock_count,
                "pending_tasks": pending_tasks
            }
        )
    # 4. Главная страница Делопроизводителя (с выводом Центра Задач, Виджет составления приказов, Панель уведомлений приказов или комиссий)
    elif user.role == UserRole.CLERK or user.role.value == "CLERK":
        # 1. Сбор списков для выпадающих полей формы виджета приказа
        wh_res = await db.execute(select(Warehouse).order_by(Warehouse.name))
        warehouses = wh_res.scalars().all()

        emp_res = await db.execute(select(Employee).where(Employee.is_active == True).order_by(Employee.last_name))
        employees = emp_res.scalars().all()

        # 2. Сбор приказов, где ТЕКУЩИЙ делопроизводитель назначен председателем или членом
        my_orders_stmt = (
            select(InventoryOrder)
            .where(
                InventoryOrder.is_active == True,
                text(
                    f"(chairman_id = {user.id} OR commission_members::jsonb @> '[{user.id}]')"
                )
            )
            .options(joinedload(InventoryOrder.warehouse))
        )
        my_orders_res = await db.execute(my_orders_stmt)
        my_active_orders = my_orders_res.scalars().all()

        return templates.TemplateResponse(
            request=request,
            name="dashboard/clerk_main.html",
            context={
                "request": request,
                "user": user,
                "widget_status": widget_status,
                "warehouses": warehouses,
                "employees": employees,
                "my_active_orders": my_active_orders,
                "current_user_id": user.id
            }
        )
    # 5. Редиректы для остальных ролей сотрудников
    elif user.role == UserRole.SUPPLY_OFFICER:
        return RedirectResponse(url="/materials", status_code=status.HTTP_303_SEE_OTHER)
    
    else:
        return RedirectResponse(url="/pto/tasks", status_code=status.HTTP_303_SEE_OTHER)


# === ЭНДПОИНТЫ УПРАВЛЕНИЯ ВИДЖЕТАМИ ДЛЯ АДМИНИСТРАТОРА ===

@router.get("/manage", response_class=HTMLResponse)
async def get_manage_widgets_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Страница панели управления виджетами (доступна только SUPER_ADMIN)"""
    if user.role != UserRole.SUPER_ADMIN:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    stmt = select(DashboardWidget).order_by(DashboardWidget.sort_order.asc())
    res = await db.execute(stmt)
    widgets = res.scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="dashboard/manage_widgets.html",
        context={
            "request": request,
            "user": user,
            "widgets": widgets,
            "all_roles": [r.value for r in UserRole]  # Передаем список всех ролей для чекбоксов
        }
    )

@router.post("/manage/save", response_class=RedirectResponse)
async def save_widget_configuration(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Обработка HTML-формы: сохранение доступов ролей к виджетам"""
    if user.role != UserRole.SUPER_ADMIN:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    form_data = await request.form()
    
    stmt = select(DashboardWidget)
    res = await db.execute(stmt)
    widgets = res.scalars().all()

    for widget in widgets:
        # Извлекаем массив выбранных ролей для конкретного виджета
        selected_roles = form_data.getlist(f"roles_{widget.widget_key}")
        widget.allowed_roles = selected_roles

    await db.commit()
    return RedirectResponse(url="/dashboard/manage", status_code=status.HTTP_303_SEE_OTHER)