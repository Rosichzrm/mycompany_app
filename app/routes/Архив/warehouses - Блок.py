from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Optional

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required, get_current_user
from app.models.company import Employee, UserRole
from app.models.warehouse import Warehouse, Stock, WarehouseDeleteRequest, MaterialTransaction
from app.repositories.material import MaterialRepository
from app.repositories.warehouse import WarehouseRepository
from app.services.warehouse import WarehouseService
from app.models.audit import AuditLog

router = APIRouter(prefix="/warehouses", tags=["Warehouses"])
   
ALLOWED_WAREHOUSE_ROLES = [
    UserRole.SUPER_ADMIN,
    UserRole.CHIEF_ENGINEER,
    UserRole.WAREHOUSE_KEEPER,
    UserRole.SUPPLY_OFFICER,
    UserRole.PRODUCTION_MASTER,
    UserRole.PTO_HEAD,
    UserRole.PTO_ENGINEER
]

@router.get("/transfer/{material_id}", response_class=HTMLResponse)
async def get_transfer_form(
    material_id: int, 
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Получение формы внутреннего перемещения для модального окна"""
    mat_repo = MaterialRepository(db)
    material = await mat_repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Номенклатура не найдена")
    
    wh_result = await db.execute(select(Warehouse).order_by(Warehouse.name))
    all_warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_transfer.html",
        context={"request": request, "material": material, "all_warehouses": all_warehouses, "user": user}
    )

@router.post("/transfer/{material_id}", response_class=HTMLResponse)
async def process_transfer(
    request: Request,
    material_id: int, 
    from_warehouse_id: int = Form(...),
    to_warehouse_id: int = Form(...),
    amount: float = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Обработка межскладского перемещения ТМЦ"""
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Недостаточно прав для проведения внутренних перемещений."},
            headers={"HX-Retarget": "#transfer-error"}
        )
        
    if from_warehouse_id == to_warehouse_id:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Склад списания и склад зачисления не могут совпадать."},
            headers={"HX-Retarget": "#transfer-error"}
        )
    
    wh_service = WarehouseService(db)
    try:
        # Делегируем логику атомарного трансфера нашему сервису
        await wh_service.transfer_material(material_id, from_warehouse_id, to_warehouse_id, amount)
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#transfer-error"} 
        )

    mat_repo = MaterialRepository(db)
    materials = await mat_repo.get_all()
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
        context={"request": request, "materials": materials, "user": user},
        headers={"HX-Trigger": "closeModal"}
    )
 
@router.get("/add-stock/{material_id}", response_class=HTMLResponse)
async def get_add_stock_form(
    material_id: int, 
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Получение формы оприходования ТМЦ на склад"""
    mat_repo = MaterialRepository(db)
    material = await mat_repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Номенклатура не найдена")
    
    wh_result = await db.execute(select(Warehouse).order_by(Warehouse.name))
    warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_add_stock.html",
        context={"request": request, "material": material, "warehouses": warehouses, "user": user}
    )

@router.post("/add-stock/{material_id}", response_class=HTMLResponse)
async def process_add_stock(
    request: Request, 
    material_id: int,
    warehouse_id: int = Form(...),
    amount: float = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Проведение оприходования ТМЦ через сервис"""
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Недостаточно прав для оприходования ТМЦ."},
            headers={"HX-Retarget": "#add-stock-error"}
        )

    if amount <= 0:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Количество для оприходования должно быть строго больше нуля."},
            headers={"HX-Retarget": "#add-stock-error"}
        )

    wh_service = WarehouseService(db)
    try:
        await wh_service.add_material_stock(material_id, warehouse_id, amount)
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#add-stock-error"}
        )
    
    mat_repo = MaterialRepository(db)
    materials = await mat_repo.get_all()
    return templates.TemplateResponse(
        request=request,               
        name="partials/materials_list.html",
        context={"request": request, "materials": materials, "user": user},
        headers={"HX-Trigger": "closeModal"} 
    )

@router.get("/new", response_class=HTMLResponse)
async def new_warehouse_form(request: Request, user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))):
    """Получение формы добавления нового склада"""
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_add.html",
        context={"request": request, "user": user}
    )

@router.post("/add", response_class=HTMLResponse)
async def add_warehouse(
    request: Request,
    response: Response,
    name: str = Form(...),
    db: AsyncSession = Depends(get_db),
    curent_admin = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Создание нового физического склада"""
    existing = await db.execute(select(Warehouse).where(Warehouse.name == name))
    if existing.scalar_one_or_none():
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "Склад с таким названием уже существует"},
            headers={"HX-Retarget": "#warehouse-error-container"}
        )
        
    new_wh = Warehouse(name=name)
    db.add(new_wh)
    await db.commit()
    
    response.headers["HX-Trigger"] = "closeModal, updateWarehouseLists"
    return ""

@router.get("/delete-request-modal/{warehouse_id}", response_class=HTMLResponse)
async def get_delete_request_modal(
    request: Request, 
    warehouse_id: int, 
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Открытие модального окна для оформления заявки на ликвидацию склада"""
    from sqlalchemy import func, case
    
    # ХАРДКОД-ЗАЩИТА: Главный склад (id=1) удалять категорически запрещено
    if warehouse_id == 1:
        return templates.TemplateResponse(
            request=request,
            name="partials/modal_warehouse_delete_request.html", 
            context={
                "request": request, 
                "warehouse_id": warehouse_id,
                "is_main_warehouse": True,  # Флаг блокировки для HTML
                "warehouse_status": "FORBIDDEN",
                "other_warehouses": []
            }
        )

    # Получаем сумму всех остатков на этом складе
    sum_res = await db.execute(
        select(func.sum(Stock.amount)).where(Stock.warehouse_id == warehouse_id)
    )
    total_amount = sum_res.scalar() or 0.0

    # Также проверяем, есть ли вообще хоть одна запись в таблице stocks для этого склада
    # (нужно, чтобы поймать ситуацию, когда amount равен ровно 0, но строка существует)
    count_res = await db.execute(
        select(func.count(Stock.id)).where(Stock.warehouse_id == warehouse_id)
    )
    total_records = count_res.scalar() or 0

    # Определяем точный статус склада
    if total_amount > 0:
        warehouse_status = "HAS_PHYSICAL_STOCKS"  # Есть реальный товар (Вариант А)
    elif total_records > 0 and total_amount == 0:
        warehouse_status = "HAS_VIRTUAL_STOCKS"   # Записи есть, но они нулевые / виртуальные (Вариант Б)
    else:
        warehouse_status = "ABSOLUTELY_EMPTY"     # Новый, абсолютно чистый склад (Вариант В)

    # Список других складов: Сортируем так, чтобы склад с id=1 всегда шел самым первым!
    wh_res = await db.execute(
        select(Warehouse)
        .where(Warehouse.id != warehouse_id)
        .order_by(
            case((Warehouse.id == 1, 0), else_=1),  # Если id == 1, вес 0 (высший приоритет), иначе 1
            Warehouse.name
        )
    )
    other_warehouses = wh_res.scalars().all()
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_delete_request.html", 
        context={
            "request": request, 
            "warehouse_id": warehouse_id,
            "warehouse_status": warehouse_status,  # Передаем статус строкой
            "other_warehouses": other_warehouses
        }
    )

@router.post("/approve-delete/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_delete(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Согласование и проведение ликвидации склада (ТОРГ-13 или Акт списания)"""
    from sqlalchemy import delete as sqlalchemy_delete

    # 1. Загружаем заявку на ликвидацию
    req_res = await db.execute(
        select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
    )
    del_request = req_res.scalar_one_or_none()
    if not del_request or del_request.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

    # 2. Собираем все текущие остатки ТМЦ на ликвидируемом складе
    stocks_res = await db.execute(
        select(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
    )
    active_stocks = stocks_res.scalars().all()

    wh_service = WarehouseService(db)

    # Вариант А: Накладная ТОРГ-13 (Внутреннее перемещение всех остатков)
    if del_request.document_type == "TORG_13":
        if not del_request.target_warehouse_id:
            raise HTTPException(status_code=400, detail="Не указан склад назначения для ТОРГ-13")
            
        for stock in active_stocks:
            if stock.amount > 0:
                await wh_service.transfer_material(
                    material_id=stock.material_id,
                    from_wh_id=del_request.warehouse_id,
                    to_wh_id=del_request.target_warehouse_id,
                    amount=stock.amount
                )

    # Вариант Б: Акт на списание ТМЦ в ноль
    elif del_request.document_type == "ACT_WRITE_OFF":
        for stock in active_stocks:
            if stock.amount > 0:
                await wh_service.remove_material_stock(
                    material_id=stock.material_id,
                    warehouse_id=del_request.warehouse_id,
                    amount=stock.amount,
                    actor_id=del_request.requester_id,
                    act_number=f"АКТ-ЛИКВ-{request_id}",
                    reason=f"Ликвидация склада. Тип: {del_request.reason_type}"
                )

    # Вариант В: DIRECT_DELETE (Склад изначально пуст)
    elif del_request.document_type == "DIRECT_DELETE":
        # Никаких проводок и списаний ТМЦ не требуется, просто фиксируем лог
        pass

    # 3. Физическое удаление остатков (даже нулевых строк) и склада из системы
    await db.execute(
        sqlalchemy_delete(Stock).where(Stock.warehouse_id == del_request.warehouse_id)
    )
    
    wh_res = await db.execute(
        select(Warehouse).where(Warehouse.id == del_request.warehouse_id)
    )
    warehouse = wh_res.scalar_one_or_none()
    if warehouse:
        await db.delete(warehouse)
        
    # Логируем операцию перед коммитом
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role, # Используем написанное ранее свойство
        action="Одобрение заявки на удаление склада",
        details=f"Утверждена ликвидация склада ID {del_request.warehouse_id}. Документ: {del_request.document_type}"
    )
    db.add(log_entry)

    # Переводим статус заявки в архивный
    del_request.status = "approved"
    await db.commit()

    # Возвращаем пустой ответ для HTMX, чтобы обновить списки через фронтенд
    return HTMLResponse(
        content="", 
        headers={"HX-Trigger": "updateWarehouseLists"}
    )
@router.post("/request-delete", response_class=HTMLResponse)
async def create_delete_request(
    request: Request,
    warehouse_id: int = Form(...),
    document_type: str = Form(...),
    description: str = Form(...),
    target_warehouse_id: Optional[int] = Form(None),
    reason_type: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Первичное создание заявки на ликвидацию склада и отправка в Центр Задач"""
    
    # Создаем объект заявки со статусом 'pending' (Ожидает проверки)
    new_request = WarehouseDeleteRequest(
        warehouse_id=warehouse_id,
        document_type=document_type,
        description=description,
        target_warehouse_id=target_warehouse_id,
        reason_type=reason_type,
        status="pending",
        requester_id=current_user.id  # Фиксируем, кто инициировал ликвидацию
    )
    
    db.add(new_request)
    await db.commit()
    
    # Отправляем HTMX-триггеры на фронтенд: 
    # 1. Закрыть модальное окно. 
    # 2. Обновить Центр задач/Уведомления на экранах админа и бухгалтера.
    response = HTMLResponse(content="")
    response.headers["HX-Trigger"] = "closeModal, updateTaskCenter"
    return response
# Роут не согласования заявки на удаление склада
@router.post("/reject-delete/{request_id}", response_class=HTMLResponse)
async def reject_warehouse_delete(
    request_id: int,
    comment: str = Form(...),  # Причина отказа из формы
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Отклонение заявки на ликвидацию склада с указанием причины"""
    
    # 1. Находим заявку
    req_res = await db.execute(
        select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
    )
    del_request = req_res.scalar_one_or_none()
    
    if not del_request or del_request.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

    # 2. Обновляем статус и записываем причину отказа в описание или логи
    del_request.status = "rejected"
    del_request.description = f"{del_request.description or ''} | ОТКАЗАНО: {comment}"
    
     # Логируем операцию перед коммитом
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role, # Используем написанное ранее свойство
        action="Отклонение заявкина удаление склада",
        details=f"Утверждена ликвидация склада ID {del_request.warehouse_id}. Документ: {del_request.document_type}"
    )
    db.add(log_entry)
    
    await db.commit()

    # 3. Возвращаем пустой ответ и триггерим обновление списков задач
    return HTMLResponse(
        content="", 
        headers={"HX-Trigger": "closeModal, updateWarehouseLists, updateTaskCenter"}
    )
@router.post("/archive-delete-request/{request_id}", response_class=HTMLResponse)
async def archive_delete_request(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.WAREHOUSE_KEEPER, UserRole.SUPER_ADMIN]))
):
    """Архивация отклонённой заявки пользователем (кнопка Прочитано)"""
    stmt = select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
    res = await db.execute(stmt)
    del_request = res.scalar_one_or_none()
    
    if not del_request:
        raise HTTPException(status_code=404, detail="Заявка не найдена")
        
    # Переводим в архивный статус
    del_request.status = "archived"
    await db.commit()
    
    # Возвращаем пустой ответ для HTMX, чтобы карточка плавно исчезла
    return HTMLResponse(content="", headers={"HX-Trigger": "updateWarehouseLists"})