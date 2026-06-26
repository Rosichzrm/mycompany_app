# app/routes/dashboard.py — ЧАСТЬ 1 (ОТРЕДАКТИРОВАННАЯ)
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
    """Единая главная страница (Центр задач) с динамическим позиционированием виджетов по зонам"""

    # 1. Извлекаем ВСЕ активные виджеты из базы данных для позиционного оркестратора
    stmt_widgets = select(DashboardWidget).where(DashboardWidget.is_active == True)
    res_widgets = await db.execute(stmt_widgets)
    db_widgets = res_widgets.scalars().all()

    # Сборка словаря доступности виджетов для обратной совместимости (True/False)
    # Блок активен, если для текущей роли пользователя в СУБД назначена конкретная экранная зона
    widget_status = {}
    for w in db_widgets:
        role_key = user.role.value if hasattr(user.role, 'value') else str(user.role)
        widget_status[w.widget_key] = role_key in w.placement

    # Сохраняем переменную для обратной совместимости со старыми шаблонами
    show_report_block = widget_status.get("monthly_report_block", False)

    # Собираем список активных приказов, в которых ТЕКУЩИЙ пользователь состоит в комиссии (для Зоны Г)
    # Используем нативный оператор PostgreSQL @> для поиска числа внутри JSON-массива
    user_id_num = user.id
    my_orders_stmt = (
        select(InventoryOrder)
        .where(
            InventoryOrder.is_active == True,
            text(f"(chairman_id = {user_id_num} OR commission_members::jsonb @> '[{user_id_num}]')")
        )
        .options(joinedload(InventoryOrder.warehouse))
    )
    my_orders_res = await db.execute(my_orders_stmt)
    my_active_orders = my_orders_res.scalars().all()

    # Считаем количество активных инвентаризаций в системе (для счетчика на бейдже)
    inv_count_res = await db.execute(
        select(func.count(InventorySession.id)).where(InventorySession.status == "active")
    )
    active_inventories_count = inv_count_res.scalar() or 0

    # 2. Обработка ролей с выводом Центра Задач (Администратор и Бухгалтер)
    if user.role in [UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]:
        stmt = (
            select(WarehouseDeleteRequest)
            .options(
                # 1. Загружаем автора заявки (Кладовщика) через JOIN
                joinedload(WarehouseDeleteRequest.requester),
                
                # 2. Загружаем склад назначения через JOIN
                joinedload(WarehouseDeleteRequest.target_warehouse),
                
                # 3. ИДЕАЛЬНАЯ ЦЕПОЧКА ДЛЯ СКЛАДА И ЕГО ОСТАТКОВ:
                # Сначала подгружаем сам склад через JOIN
                joinedload(WarehouseDeleteRequest.warehouse)
                # А уже внутри него жадно подтягиваем остатки и карточки материалов через подзапрос
                .selectinload(Warehouse.stocks)
                .joinedload(Stock.material)
            )
            .where(WarehouseDeleteRequest.status == "pending")  # или фильтры кладовщика
            .order_by(WarehouseDeleteRequest.created_at.desc())
        )
        tasks_res = await db.execute(stmt)
        tasks = tasks_res.scalars().all()
        
        # Динамически обогащаем каждую заявку агрегированными данными остатков
        for task in tasks:
            stock_stmt = (
                select(
                    func.sum(Stock.amount).label("total_qty"),
                    func.sum(Stock.amount * 150.0).label("total_sum")
                )
                .where(Stock.warehouse_id == task.warehouse_id)
            )
            stock_res = await db.execute(stock_stmt)
            stock_data = stock_res.first()
            
            task.total_qty = stock_data.total_qty or 0.0
            task.total_sum = stock_data.total_sum or 0.0
        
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
                # "user": user, 
                "tasks": tasks,
                "db_widgets": db_widgets,  # ПЕРЕДАЕМ ДЛЯ ОРКЕСТРАТОРА ЗОН
                "my_active_orders": my_active_orders,  # ПЕРЕДАЕМ ДЛЯ УВЕДОМЛЕНИЙ В SIDEBAR
                "show_report_block": show_report_block,
                "active_inventories_count": active_inventories_count,
                "widget_status": widget_status,
                "current_user": user
            }
        )
    # 3. Главная страница Кладовщика (Центр задач + Динамический оркестратор виджетов)
    elif user.role == UserRole.WAREHOUSE_KEEPER:
        # Вывод Центра Задач (заявки текущего кладовщика на удаление складов)
        # 1. Тянем только те заявки, которые создал этот конкретный кладовщик
        stmt_keeper = (
            select(WarehouseDeleteRequest)
            .options(
                # 1. Загружаем автора заявки (Кладовщика) через JOIN
                joinedload(WarehouseDeleteRequest.requester),
                
                # 2. Загружаем склад назначения через JOIN
                joinedload(WarehouseDeleteRequest.target_warehouse),
                
                # 3. ИДЕАЛЬНАЯ ЦЕПОЧКА ДЛЯ СКЛАДА И ЕГО ОСТАТКОВ:
                # Сначала подгружаем сам склад через JOIN
                joinedload(WarehouseDeleteRequest.warehouse)
                # А уже внутри него жадно подтягиваем остатки и карточки материалов через подзапрос
                .selectinload(Warehouse.stocks)
                .joinedload(Stock.material)
            )
            .where(
                WarehouseDeleteRequest.requester_id == user.id,
                WarehouseDeleteRequest.status.in_(["pending", "rejected"])
            )
            .order_by(WarehouseDeleteRequest.created_at.desc())
        )
        keeper_tasks_res = await db.execute(stmt_keeper)
        keeper_tasks  = keeper_tasks_res.scalars().all()
        
        # 2. ОБЯЗАТЕЛЬНО: Обогащаем агрегированными данными, иначе карточки ТМЦ скроются!
        for task in keeper_tasks:
            stock_stmt = (
                select(
                    func.sum(Stock.amount).label("total_qty"),
                    func.sum(Stock.amount * 150.0).label("total_sum")
                )
                .where(Stock.warehouse_id == task.warehouse_id)
            )
            stock_res = await db.execute(stock_stmt)
            stock_data = stock_res.first()
            
            task.total_qty = stock_data.total_qty or 0.0
            task.total_sum = stock_data.total_sum or 0.0
        
        # А. Считаем количество активных ведомостей в работе (статус 'active')
        stmt_inv = select(sa.func.count(InventorySession.id)).where(InventorySession.status == "active")
        res_inv = await db.execute(stmt_inv)
        active_inventories_count = res_inv.scalar_one_or_none() or 0

        # Б. Считаем позиции ТМЦ, которые упали ниже минимального остатка (min_stock)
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
                "db_widgets": db_widgets,  # Передаем массив виджетов для оркестратора зон
                "my_active_orders": my_active_orders,  # Передаем список назначений кладовщика
                "widget_status": widget_status,
                "active_inventories_count": active_inventories_count,
                "critical_stock_count": critical_stock_count,
                "tasks": keeper_tasks,
                "current_user": user
            }
        )

    # 4. Главная страница Делопроизводителя (Канцелярия + Виджет составления приказов)
    elif user.role == UserRole.CLERK or user.role.value == "CLERK":
        # Сбор списков для выпадающих полей формы виджета приказа (Склады и Сотрудники)
        wh_res = await db.execute(select(Warehouse).order_by(Warehouse.name))
        warehouses = wh_res.scalars().all()

        emp_res = await db.execute(select(Employee).where(Employee.is_active == True).order_by(Employee.last_name))
        employees = emp_res.scalars().all()

        return templates.TemplateResponse(
            request=request,
            name="dashboard/clerk_main.html",
            context={
                "request": request,
                # "user": user,
                "db_widgets": db_widgets,  # Передаем массив виджетов для оркестратора зон
                "widget_status": widget_status,
                "warehouses": warehouses,
                "employees": employees,
                "my_active_orders": my_active_orders,  # Передаем для Зоны Г (Боковая панель)
                "active_inventories_count": active_inventories_count,
                "current_user": user
            }
        )
        
    # 5. Редиректы для остальных ролей сотрудников (Снабжение, ПТО и др.)
    elif user.role == UserRole.SUPPLY_OFFICER:
        return RedirectResponse(url="/materials", status_code=status.HTTP_303_SEE_OTHER)
    
    else:
        return RedirectResponse(url="/pto/tasks", status_code=status.HTTP_303_SEE_OTHER)
    
# =========================================================================
# ЭНДПОИНТЫ ДИНАМИЧЕСКОГО КОНСТРУКТОРА ЗОН ДЛЯ АДМИНИСТРАТОРА
# =========================================================================

@router.get("/manage/roles-widgets", response_class=HTMLResponse)
async def get_roles_widgets_matrix(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Страница координатной матрицы привязки виджетов к ролям системы"""
    if user.role != UserRole.SUPER_ADMIN:
        return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    stmt = select(DashboardWidget).order_by(DashboardWidget.sort_order.asc())
    res = await db.execute(stmt)
    widgets = res.scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="dashboard/manage_roles_widgets.html", # Наш старый файл матрицы выпадающих списков
        context={
            "request": request,
            "current_user": user,
            "widgets": widgets,
            "all_roles": [r.value for r in UserRole]
        }
    )

# @router.get("/manage", response_class=HTMLResponse)
# async def get_manage_widgets_page(
    # request: Request,
    # db: AsyncSession = Depends(get_db),
    # user: Employee = Depends(get_current_user)
# ):
    # """Страница конструктора размещения виджетов по экранным зонам (Только SUPER_ADMIN)"""
    # if user.role != UserRole.SUPER_ADMIN:
        # return RedirectResponse(url="/dashboard", status_code=status.HTTP_303_SEE_OTHER)

    # # Вытаскиваем все виджеты, упорядоченные по приоритету сортировки
    # # stmt = select(DashboardWidget).order_by(DashboardWidget.sort_order.asc())
    
    # # Вытаскиваем сотрудников вместе с их должностями и отделами
    # stmt = (
            # select(Employee)
            # .options(joinedload(Employee.department))
            # # .where(Employee.is_active == True)
            # .order_by(Employee.last_name.asc())
        # )
    
    # res = await db.execute(stmt)
    # employees_list = res.scalars().all()

    # # Массив текстовых представлений ролей для генерации матрицы настроек
    # all_roles = [r.value for r in UserRole]

    # return templates.TemplateResponse(
        # request=request,
        # # name="dashboard/manage_user.html",
        # # name="dashboard/manage_widgets.html",
        # name="dashboard/manage_employees.html",
        # context={
            # "request": request,
            # "user": user,
            # "employees": employees_list
        # }
    # )

@router.post("/save-widget-permissions")
async def save_widget_permissions(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(get_current_user)
):
    """Асинхронное HTMX-сохранение выбранной координатной зоны для конкретного виджета и роли"""
    if user.role != UserRole.SUPER_ADMIN:
        return JSONResponse(status_code=403, content={"detail": "Доступ заблокирован"})
    form_data = await request.form()
    widget_key = form_data.get("widget_key")
    
    # Ищем настраиваемый виджет в СУБД PostgreSQL 17
    stmt = select(DashboardWidget).where(DashboardWidget.widget_key == widget_key)
    res = await db.execute(stmt)
    widget = res.scalar_one_or_none()
    
    if not widget:
        return HTMLResponse(content='<span class="text-danger small">Ошибка: виджет не найден</span>', status_code=404)

    # Пересобираем карту размещения по зонам на основе выпадающих списков Select
    new_placement = {}
    for key, value in form_data.items():
        if key.startswith("placement_") and value != "none":
            # Вырезаем префикс "placement_", чтобы получить чистый ключ роли (например, "SUPER_ADMIN")
            role_name = key.replace("placement_", "")
            new_placement[role_name] = value
            
    # Записываем обновленный JSON-маппинг в базу данных
    widget.placement = new_placement
    await db.commit()
    
    # Печатаем в консоль uvicorn для отладки — вы сразу увидите, что записалось в базу!
    print(f"⚙️ [ПАНЕЛЬ ERP] Для виджета {widget_key} успешно сохранены зоны: {new_placement}")
    
    # Возвращаем легкий изолированный бейдж. Анимация fade-in подсветит его в шапке блока
    return HTMLResponse(content='<span class="save-badge">✓ Расположение сохранено</span>')
    
# =========================================================================
# ЭНДПОИНТ КОТОРЫЙ САМ АВТОМАТИЧЕСКИЙ ЗАПРАШИВАЕТ СПИСОК ЗАДАЧ
# =========================================================================

@router.get("/tasks/refresh", response_class=HTMLResponse)
async def refresh_task_center(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(get_current_user)
):
    """Фоновое обновление Центра задач для HTMX-триггеров"""
    # Извлекаем только активные задачи
    stmt = (
        select(WarehouseDeleteRequest)
        .options(
            # 1. Загружаем автора заявки (Кладовщика) через JOIN
            joinedload(WarehouseDeleteRequest.requester),
            
            # 2. Загружаем склад назначения через JOIN
            joinedload(WarehouseDeleteRequest.target_warehouse),
            
            # 3. ИДЕАЛЬНАЯ ЦЕПОЧКА ДЛЯ СКЛАДА И ЕГО ОСТАТКОВ:
            # Сначала подгружаем сам склад через JOIN
            joinedload(WarehouseDeleteRequest.warehouse)
            # А уже внутри него жадно подтягиваем остатки и карточки материалов через подзапрос
            .selectinload(Warehouse.stocks)
            .joinedload(Stock.material)
        )
    )
    
     # ФИКС МАРШРУТИЗАЦИИ: Разделяем выборку по ролям в зависимости от того, кто вызвал обновление
    if current_user.role in [UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]:
        # Админ и бухгалтер видят ВСЕ новые заявки
        stmt = stmt.where(WarehouseDeleteRequest.status == "pending")
    else:
        # Кладовщик видит только СВОИ новые и отклонённые заявки
        stmt = stmt.where(
            WarehouseDeleteRequest.requester_id == current_user.id,
            WarehouseDeleteRequest.status.in_(["pending", "rejected"])
        )
        
    stmt = stmt.order_by(WarehouseDeleteRequest.created_at.desc())
    res = await db.execute(stmt)
    tasks = res.scalars().all()
    
    # Обогащаем данными остатков
    for task in tasks:
        stock_stmt = (
            select(
                func.sum(Stock.amount).label("total_qty"),
                func.sum(Stock.amount * 150.0).label("total_sum")
            )
            .where(Stock.warehouse_id == task.warehouse_id)
        )
        stock_res = await db.execute(stock_stmt)
        stock_data = stock_res.first()
        task.total_qty = stock_data.total_qty or 0.0
        task.total_sum = stock_data.total_sum or 0.0
    
    # Рендерим ТОЛЬКО список карточек, без всей тяжелой страницы админа
    return templates.TemplateResponse(
        request=request,
        name="partials/task_center_list.html",
        context={"request": request, "tasks": tasks, "current_user": current_user}
    )