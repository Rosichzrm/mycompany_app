# app\routes\warehouses.py
from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, case, delete as sqlalchemy_delete
from typing import Optional, Annotated
from pydantic import BaseModel, BeforeValidator

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required, get_current_user
from app.models.company import Employee, UserRole
from app.models.warehouse import Warehouse, Stock, WarehouseDeleteRequest, MaterialTransaction
from app.repositories.material import MaterialRepository
from app.repositories.warehouse import WarehouseRepository
from app.services.warehouse import WarehouseService
from app.services.warehouse_workflow import WarehouseWorkflowService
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

 #
 # * =========================================================================
 # * ВАЛИДАЦИЯ И СХЕМЫ ДАННЫХ (PYDANTIC)
 # * =========================================================================
 #

def cast_to_int(v):
    """Преобразует строковые ID из HTML-форм ('1', '3') в чистые Integer для базы данных"""
    if v is None or v == "" or v == "none" or v == "null":
        return None
    try:
        return int(v)
    except (ValueError, TypeError):
        return v

# Умные типы данных, автоматически удаляющие кавычки у чисел при парсинге JSON
SmartInt = Annotated[int, BeforeValidator(cast_to_int)]
SmartOptionalInt = Annotated[Optional[int], BeforeValidator(cast_to_int)]

class WarehouseDeleteRequestCreate(BaseModel):
    """Схема приема JSON-данных при создании заявки на ликвидацию склада"""
    warehouse_id: SmartInt
    document_type: str
    description: str
    target_warehouse_id: SmartOptionalInt = None
    reason_type: Optional[str] = None


# /**
 # * =========================================================================
 # * ЭНДПОИНТЫ ВНУТРЕННЕГО ПЕРЕМЕЩЕНИЯ И ОПРИХОДОВАНИЯ ТМЦ
 # * =========================================================================
 # */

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
    
    wh_result = await db.execute(select(Warehouse).where(Warehouse.is_active == True).order_by(Warehouse.name))
    all_warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_transfer.html",
        context={"request": request, "material": material, "all_warehouses": all_warehouses, "current_user": user}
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
        await wh_service.transfer_material(material_id, from_warehouse_id, to_warehouse_id, amount)
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#transfer-error"} 
        )

    mat_repo = MaterialRepository(db)
    materials = await mat_repo.get_all()
    
    # ВЫЧИСЛЯЕМ ПРАВА ДЛЯ ШАБЛОНА
    can_add = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]
    can_remove = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]
    
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
        context={
            "request": request, 
            "materials": materials, 
            "current_user": user,
            "can_add_stock": can_add,
            "can_remove_stock": can_remove
            },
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
    
    wh_result = await db.execute(select(Warehouse).where(Warehouse.is_active == True).order_by(Warehouse.name))
    warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_add_stock.html",
        context={"request": request, "material": material, "warehouses": warehouses, "current_user": user}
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
    
    # ВЫЧИСЛЯЕМ ПРАВА ДЛЯ ШАБЛОНА, ЧТОБЫ КНОПКИ НЕ ИСЧЕЗАЛИ
    can_add = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]
    can_remove = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]
    
    return templates.TemplateResponse(
        request=request,               
        name="partials/materials_list.html",
        context={
            "request": request, 
            "materials": materials, 
            "current_user": user,
            "can_add_stock": can_add,
            "can_remove_stock": can_remove
            },
        headers={"HX-Trigger": "closeModal"} 
    )

@router.get("/new", response_class=HTMLResponse)
async def new_warehouse_form(
    request: Request, 
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """ПОЛУЧЕНИЕ ЧИСТОЙ ФОРМЫ СОЗДАНИЯ СКЛАДА"""
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_add.html",  # Ссылается строго на файл добавления!
        context={"request": request, "user": user}
    )

@router.post("/add", response_class=HTMLResponse)
async def add_warehouse(
    request: Request,
    name: str = Form(...),
    description: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """ОБРАБОТКА ФОРМЫ СОЗДАНИЯ СКЛАДА"""
    existing_result = await db.execute(select(Warehouse).where(Warehouse.name == name))
    existing_wh = existing_result.scalar_one_or_none()
    
    if existing_wh:
        # Если склад в архиве (is_active == False)
        if not existing_wh.is_active:
            return templates.TemplateResponse(
                request=request,
                name="partials/error_message.html",  # Возвращаем стандартную плашку ошибки
                context={
                    "request": request, 
                    "message": f"Склад «{name}» находится в архиве. Используйте Центр Задач для расконсервации.",
                    "alert_title": "Объект в архиве",
                    "alert_type": "alert-warning"
                },
                headers={"HX-Retarget": "#warehouse-error-container"}
            )
        
        # Если склад уже активен
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={
                "request": request, 
                "message": "Активный склад с таким названием уже существует.",
                "alert_title": "Дублирование данных",
                "alert_type": "alert-danger"
            },
            headers={"HX-Retarget": "#warehouse-error-container"}
        )
    # 2. Проверяем, нет ли уже такой же ЗАЯВКИ на согласовании (чтобы не спамить)
    dup_req = await db.execute(
        select(WarehouseDeleteRequest).where(
            WarehouseDeleteRequest.document_type == "NEW_WAREHOUSE",
            WarehouseDeleteRequest.description.like(f"ОТКРЫТИЕ_СКЛАДА: {name}%"),
            WarehouseDeleteRequest.status == "pending"
        )
    )
    if dup_req.scalar_one_or_none():
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Заявка на создание этого склада уже находится на рассмотрении бухгалтерии.", "alert_title": "Заявка уже отправлена", "alert_type": "alert-warning"}
        )
        
    # 3. Создаем объект заявки документооборота
    new_request = WarehouseDeleteRequest(
        warehouse_id=1, # Физического склада еще нет!
        document_type="NEW_WAREHOUSE", # Наш новый тип документа
        description=f"ОТКРЫТИЕ_СКЛАДА: {name} | Обоснование: {description}",
        status="pending",
        requester_id=current_user.id
    )
    
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role,
        action="Направление заявки на создание склада",
        details=f"Создана заявка на открытие склада ID {new_request.warehouse_id}. Документ: {new_request.document_type}"
    )
    new_request
    db.add(log_entry)
    db.add(new_request)
    await db.commit()
    
    # Закрываем модалку создания и обновляем Центр задач у кладовщика
    return HTMLResponse(
        content="", 
        headers={"HX-Trigger": "closeModal, updateTaskCenter"}
    )
    
# /**
 # * =========================================================================
 # * ЭНДПОИНТЫ ДОКУМЕНТООБОРОТА И ЛИКВИДАЦИИ СКЛАДОВ
 # * =========================================================================
 # */

@router.get("/delete-request-modal/{warehouse_id}", response_class=HTMLResponse)
async def get_delete_request_modal(
    request: Request, 
    warehouse_id: int, 
    action: Optional[str] = None,  # Добавили перехват параметра из URL
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Открытие универсального модального окна документооборота (Ликвидация / Расконсервация)"""
    from sqlalchemy import func, case
    from sqlalchemy.orm import joinedload
    
    # 1. Защита Главного склада
    if warehouse_id == 1:
        return templates.TemplateResponse(
            request=request, name="partials/modal_warehouse_delete_request.html", 
            context={"request": request, "warehouse_id": warehouse_id, "is_main_warehouse": True, "warehouse_status": "FORBIDDEN", "other_warehouses": []}
        )

    # 2. ИСПРАВЛЕНО: Если передан маркер восстановления из архива
    if action == "restore":
        # Получаем имя склада для красивого вывода в шаблоне
        wh_res = await db.execute(select(Warehouse).where(Warehouse.id == warehouse_id))
        warehouse_obj = wh_res.scalar_one_or_none()
        
        return templates.TemplateResponse(
            request=request,
            name="partials/modal_warehouse_delete_request.html", 
            context={
                "request": request, 
                "warehouse_id": warehouse_id,
                "is_main_warehouse": False,
                "warehouse_status": "RESTORE_MODE",  # ФИКС: Включаем режим восстановления!
                "warehouse_name": warehouse_obj.name if warehouse_obj else "Архивный склад",
                "other_warehouses": []
            }
        )

    # --- ВСЯ ВАША СТАРАЯ ЛОГИКА ДЛЯ ОБЫЧНОЙ ЛИКВИДАЦИИ ОСТАЕТСЯ НЕТРОНУТОЙ ---
    stocks_stmt = select(Stock).options(joinedload(Stock.material)).where(Stock.warehouse_id == warehouse_id)
    stocks_res = await db.execute(stocks_stmt)
    warehouse_stocks = stocks_res.scalars().all()

    total_amount = sum(stock.amount for stock in warehouse_stocks if stock.amount)
    total_records = len(warehouse_stocks)

    if total_amount > 0:
        warehouse_status = "HAS_PHYSICAL_STOCKS"
    elif total_records > 0 and total_amount == 0:
        warehouse_status = "HAS_VIRTUAL_STOCKS"
    else:
        warehouse_status = "ABSOLUTELY_EMPTY"
    
    # Список других складов: Сортируем так, чтобы склад с id=1 всегда шел самым первым!
    wh_res = await db.execute(select(Warehouse).where(Warehouse.is_active == True, Warehouse.id != warehouse_id).order_by(case((Warehouse.id == 1, 0), else_=1), Warehouse.name))
    other_warehouses = wh_res.scalars().all()

    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_delete_request.html", 
        context={
            "request": request, 
            "warehouse_id": warehouse_id,
            "is_main_warehouse": False,
            "warehouse_status": warehouse_status,
            "other_warehouses": other_warehouses,
            "warehouse_stocks": warehouse_stocks
        }
    )

@router.post("/request-delete", response_class=HTMLResponse)
async def create_delete_request(
    warehouse_id: int = Form(...),
    document_type: str = Form(...),
    description: str = Form(...),
    target_warehouse_id: Optional[int] = Form(None),
    reason_type: Optional[str] = Form(None),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Первичное создание заявки на ликвидацию склада и отправка в Центр Задач"""
    
    # Жесткая защита сервера от удаления Главного склада
    if warehouse_id == 1:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Ликвидация Главного склада (ID: 1) запрещена архитектурой безопасности."
        )
        
    # Защита от перемещения остатков на самого себя
    if target_warehouse_id and warehouse_id == target_warehouse_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Склад назначения для ТОРГ-13 не может совпадать с ликвидируемым складом."
        )

    # Создаем объект заявки
    new_request = WarehouseDeleteRequest(
        warehouse_id=warehouse_id,
        document_type=document_type,
        description=description,
        target_warehouse_id=target_warehouse_id if target_warehouse_id else None,
        reason_type=reason_type if reason_type else None,
        status="pending",
        requester_id=current_user.id
    )
    
    db.add(new_request)
    await db.commit()
    
    # Отправляем сигналы на закрытие окон и обновление списков задач
    response = HTMLResponse(content="")
    response.headers["HX-Trigger"] = "closeModal, updateTaskCenter"
    return response
    
@router.post("/approve-delete/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_delete(
    request: Request,
    request_id: int, 
    db: AsyncSession = Depends(get_db), 
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    # Вызываем сервис документооборота ликвидации
    workflow_service = WarehouseWorkflowService(db)
    await workflow_service.process_warehouse_liquidation(request_id, current_user)
    await db.commit()
    return HTMLResponse(content="", status_code=200, headers={"HX-Trigger": "updateWarehouseLists, updateTaskCenter"})
    
@router.post("/reject-delete/{request_id}", response_class=HTMLResponse)
async def reject_warehouse_delete(
    request_id: int,
    comment: str = Form(...),  # Причина отказа по-прежнему принимается обычной формой
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Отклонение заявки на ликвидацию склада с указанием причины"""
    
    req_res = await db.execute(
        select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
    )
    del_request = req_res.scalar_one_or_none()
    
    if not del_request or del_request.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

    del_request.status = "rejected"
    del_request.description = f"{del_request.description or ''} | ОТКАЗАНО: {comment}"
    
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role,
        action="Отклонение заявки на удаление склада",
        details=f"Отклонена ликвидация склада ID {del_request.warehouse_id}. Документ: {del_request.document_type}"
    )
    db.add(log_entry)
    await db.commit()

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
        
    del_request.status = "archived"
    await db.commit()
    
    return HTMLResponse(content="", headers={"HX-Trigger": "updateWarehouseLists"})
    
@router.post("/restore/{warehouse_id}", response_class=HTMLResponse)
async def restore_warehouse_from_archive(
    warehouse_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Восстановление склада из архивного состояния (is_active = True)"""
    res = await db.execute(select(Warehouse).where(Warehouse.id == warehouse_id))
    warehouse = res.scalar_one_or_none()
    
    if not warehouse:
        raise HTTPException(status_code=404, detail="Склад не найден")
        
    # Переводим склад обратно в активное состояние
    warehouse.is_active = True
    
    # Фиксируем восстановление в журнале безопасности
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role,
        action="Восстановление склада из архива",
        details=f"Склад «{warehouse.name}» (ID: {warehouse_id}) успешно возвращен в эксплуатацию."
    )
    db.add(log_entry)
    await db.commit()
    
    # Информируем HTMX: закрыть текущее окно и обновить списки ТМЦ
    return HTMLResponse(
        content="", 
        headers={"HX-Trigger": "closeModal, updateWarehouseLists"}
    )
    
@router.post("/request-restore", response_class=HTMLResponse)
async def create_restore_request(
    warehouse_id: int = Form(...),
    description: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Создание заявки на восстановление склада из архива и отправка в Центр Задач"""
    
    # Создаем объект заявки со статусом 'pending' (Ожидает проверки)
    # Используем тот же класс модели документооборота, но пишем тип "RESTORE_WAREHOUSE"
    new_request = WarehouseDeleteRequest(
        warehouse_id=warehouse_id,
        document_type="RESTORE_WAREHOUSE", # Указываем тип документа для бухгалтерии/админа
        description=description,
        status="pending",
        requester_id=current_user.id
    )
    
    db.add(new_request)
    await db.commit()
    
    # Отправляем сигналы: закрыть модалку и мгновенно обновить Центр Задач у админа и бухгалтера
    response = HTMLResponse(content="")
    response.headers["HX-Trigger"] = "closeModal, updateTaskCenter"
    return response
 
@router.get("/reject-modal/{request_id}", response_class=HTMLResponse)
async def get_reject_comment_modal(
    request: Request,
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """ФИКС 404: Открытие модального окна для ввода причины отклонения заявки"""
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_reject_reason.html",  # Шаблон окна с полем комментария
        context={"request": request, "request_id": request_id}
    )

@router.post("/approve-restore/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_restore(
    request: Request,  # ФИКС 404: Добавлен обязательный объект request в аргументы!
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):    
    """Бухгалтерское/Административное согласование возвращения склада из архива"""
    
    req_res = await db.execute(
        select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id)
    )
    restore_request = req_res.scalar_one_or_none()
    if not restore_request or restore_request.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

    wh_res = await db.execute(
        select(Warehouse).where(Warehouse.id == restore_request.warehouse_id)
    )
    warehouse = wh_res.scalar_one_or_none()
    if not warehouse:
        raise HTTPException(status_code=404, detail="Объект склада не найден")

    # Переводим склад обратно в активный режим
    warehouse.is_active = True
    
    # Записываем операцию в журнал системного аудита
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role,
        action="Одобрение расконсервации склада",
        details=f"Утверждена расконсервация склада «{warehouse.name}» (ID {warehouse.id})."
    )
    db.add(log_entry)

    # Закрываем заявку, меняя статус на одобренный
    # restore_request.status = "approved"
    workflow_service = WarehouseWorkflowService(db)
    await workflow_service.process_warehouse_liquidation(request_id, current_user)
    await db.commit()

    # Возвращаем пустой ответ и триггерим JS-слушатели на полное обновление списков и центра задач
    return HTMLResponse(content="", status_code=200, headers={"HX-Trigger": "updateWarehouseLists, updateTaskCenter"})
    
@router.get("/archive-list-modal", response_class=HTMLResponse)
async def get_archive_warehouses_modal(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Открытие модального окна со списком архивных складов предприятия"""
    stmt = select(Warehouse).where(Warehouse.is_active == False).order_by(Warehouse.name)
    res = await db.execute(stmt)
    archived_warehouses = res.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_archive_list.html",
        context={"request": request, "archived_warehouses": archived_warehouses}
    )
    
@router.post("/approve-add/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_creation(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Бухгалтерское/Административное согласование и ФИЗИЧЕСКОЕ создание склада в системе"""
    
    # 1. Загружаем заявку
    req_res = await db.execute(select(WarehouseDeleteRequest).where(WarehouseDeleteRequest.id == request_id))
    add_request = req_res.scalar_one_or_none()
    if not add_request or add_request.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже обработана")

    # 2. Вытаскиваем имя нового склада из строки описания "ОТКРЫТИЕ_СКЛАДА: Имя | Обоснование: ..."
    try:
        raw_text = add_request.description.split(" | Обоснование:")[0]
        warehouse_name = raw_text.replace("ОТКРЫТИЕ_СКЛАДА: ", "").strip()
    except Exception:
        warehouse_name = f"Новый склад №{request_id}"

    # 3. Физически создаем склад в PostgreSQL
    new_warehouse = Warehouse(name=warehouse_name, is_active=True)
    db.add(new_warehouse)
    await db.flush() # Получаем сгенерированный ID нового склада
    
    # ФИКС: Перезаписываем виртуальный id=1 на НАСТОЯЩИЙ сгенерированный ID созданного склада!
    add_request.warehouse_id = new_warehouse.id
    add_request.status = "approved"

    # 4. Логируем в журнал аудита
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=current_user.role,
        action="Одобрение открытия склада",
        details=f"Утверждена организация нового склада «{warehouse_name}» (Присвоен ID: {new_warehouse.id})."
    )
    db.add(log_entry)
    await db.commit()

    # Сигнализируем HTMX мгновенно стереть карточку и обновить выпадающие списки на сайте
    return HTMLResponse(content="", status_code=200, headers={"HX-Trigger": "updateWarehouseLists, updateTaskCenter"})