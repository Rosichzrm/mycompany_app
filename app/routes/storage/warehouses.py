# app\routes\storage\warehouses.py
from typing import Optional, Annotated
from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, BeforeValidator
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, case

# Централизованные чистые импорты из доменной архитектуры v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required, get_current_user
from app.models import Employee, UserRole, Warehouse, WarehouseDeleteRequest, Stock, AuditLog
from app.repositories import WarehouseRepository, MaterialRepository
from app.services import WarehouseService

router = APIRouter(prefix="/warehouses", tags=["Управление инфраструктурой складов"])

# Валидаторы типов данных форм для Pydantic v2
def cast_to_int(v):
    if v in (None, "", "none", "null"):
        return None
    try:
        return int(v)
    except (ValueError, TypeError):
        return v

SmartInt = Annotated[int, BeforeValidator(cast_to_int)]
SmartOptionalInt = Annotated[Optional[int], BeforeValidator(cast_to_int)]

class WarehouseDeleteRequestCreate(BaseModel):
    warehouse_id: SmartInt
    document_type: str
    description: str
    target_warehouse_id: SmartOptionalInt = None
    reason_type: Optional[str] = None


@router.get("/new", response_class=HTMLResponse)
async def new_warehouse_form(
    request: Request,
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Получение чистой формы создания склада для HTMX модалки"""
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_warehouse_add.html",
        context={"request": request, "user": user}
    )


@router.post("/add", response_class=HTMLResponse)
async def add_warehouse(
    request: Request,
    name: str = Form(...),
    description: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Направление заявки на создание (открытие) нового склада в Центр Задач"""
    # ОПТИМИЗАЦИЯ v2.0: Проверяем дубликаты через быстрый селект db.scalar
    stmt = select(Warehouse).where(Warehouse.name == name)
    existing_wh = await db.scalar(stmt)
    
    if existing_wh:
        if not existing_wh.is_active:
            return templates.TemplateResponse(
                request=request, name="partials/error_message.html",
                context={
                    "request": request,
                    "message": f"Склад «{name}» находится в архиве. Используйте Центр Задач для расконсервации.",
                    "alert_title": "Объект в архиве", "alert_type": "alert-warning"
                },
                headers={"HX-Retarget": "#warehouse-error-container"}
            )
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={
                "request": request, "message": "Активный склад с таким названием уже существует.",
                "alert_title": "Дублирование данных", "alert_type": "alert-danger"
            },
            headers={"HX-Retarget": "#warehouse-error-container"}
        )

    # Защита от дублирования открытых заявок в СЭД
    dup_stmt = select(WarehouseDeleteRequest).where(
        WarehouseDeleteRequest.document_type == "NEW_WAREHOUSE",
        WarehouseDeleteRequest.description.like(f"ОТКРЫТИЕ_СКЛАДА: {name}%"),
        WarehouseDeleteRequest.status == "pending"
    )
    if await db.scalar(dup_stmt):
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={
                "request": request, "message": "Заявка на создание этого склада уже находится на рассмотрении.",
                "alert_title": "Заявка уже отправлена", "alert_type": "alert-warning"
            }
        )

    # Регистрация заявки документооборота ПТО
    new_request = WarehouseDeleteRequest(
        warehouse_id=1,  # Виртуальный маркер (физического склада еще нет)
        document_type="NEW_WAREHOUSE",
        description=f"ОТКРЫТИЕ_СКЛАДА: {name} | Обоснование: {description}",
        status="pending",
        requester_id=current_user.id
    )
    
    role_str = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=role_str,
        action="Направление заявки на создание склада",
        details=f"Создана заявка на открытие склада. Документ: {new_request.document_type}"
    )
    
    db.add(new_request)
    db.add(log_entry)
    await db.commit()

    return Response(headers={"HX-Trigger": "closeModal, updateTaskCenter"})
    
@router.get("/delete-request-modal/{warehouse_id}", response_class=HTMLResponse)
async def get_delete_request_modal(
    request: Request,
    warehouse_id: int,
    action: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Открытие универсального модального окна документооборота (Ликвидация / Расконсервация)"""
    # 1. Жесткая защита Главного склада от удаления
    if warehouse_id == 1:
        return templates.TemplateResponse(
            request=request,
            name="storage/partials/modal_warehouse_delete_request.html",
            context={
                "request": request, "warehouse_id": warehouse_id,
                "is_main_warehouse": True, "warehouse_status": "FORBIDDEN",
                "other_warehouses": []
            }
        )

    # 2. Если передан маркер расконсервации из архива
    if action == "restore":
        warehouse_obj = await db.get(Warehouse, warehouse_id)
        return templates.TemplateResponse(
            request=request,
            name="storage/partials/modal_warehouse_delete_request.html",
            context={
                "request": request, "warehouse_id": warehouse_id,
                "is_main_warehouse": False, "warehouse_status": "RESTORE_MODE",
                "warehouse_name": warehouse_obj.name if warehouse_obj else "Архивный склад",
                "other_warehouses": []
            }
        )

    # 3. Логика обычной ликвидации: собираем остатки ТМЦ через db.scalars()
    stocks_stmt = select(Stock).where(Stock.warehouse_id == warehouse_id)
    warehouse_stocks = (await db.scalars(stocks_stmt)).all()

    total_amount = sum(stock.amount for stock in warehouse_stocks if stock.amount)
    total_records = len(warehouse_stocks)

    if total_amount > 0:
        warehouse_status = "HAS_PHYSICAL_STOCKS"
    elif total_records > 0 and total_amount == 0:
        warehouse_status = "HAS_VIRTUAL_STOCKS"
    else:
        warehouse_status = "ABSOLUTELY_EMPTY"

    # Список других активных складов, где Главный склад (ID: 1) всегда идет первым
    wh_stmt = (
        select(Warehouse)
        .where(Warehouse.is_active == True, Warehouse.id != warehouse_id)
        .order_by(case((Warehouse.id == 1, 0), else_=1), Warehouse.name)
    )
    other_warehouses = (await db.scalars(wh_stmt)).all()

    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_warehouse_delete_request.html",
        context={
            "request": request, "warehouse_id": warehouse_id,
            "is_main_warehouse": False, "warehouse_status": warehouse_status,
            "other_warehouses": other_warehouses, "warehouse_stocks": warehouse_stocks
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
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Первичное создание заявки на ликвидацию склада и отправка в Центр Задач"""
    if warehouse_id == 1:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Ликвидация Главного склада запрещена.")
    if target_warehouse_id and warehouse_id == target_warehouse_id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Склады списания и назначения совпадают.")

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

    return Response(headers={"HX-Trigger": "closeModal, updateTaskCenter"})
@router.post("/approve-delete/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_delete(
    request: Request,
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Бухгалтерское/Административное одобрение ликвидации склада через выделенный Сервис"""
    # СТРОГИЙ ФИКС: Вызываем объединенный доменный WarehouseService, транзакция инкапсулирована внутри метода
    wh_service = WarehouseService(db)
    await wh_service.process_warehouse_liquidation(request_id, current_user)
    
    return Response(headers={"HX-Trigger": "updateWarehouseLists, updateTaskCenter"})


@router.post("/reject-delete/{request_id}", response_class=HTMLResponse)
async def reject_warehouse_delete(
    request_id: int,
    comment: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Отклонение заявки на ликвидацию склада с указанием причины"""
    del_request = await db.get(WarehouseDeleteRequest, request_id)
    if not del_request or del_request.status != "pending":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заявка не найдена или уже обработана")

    del_request.status = "rejected"
    del_request.description = f"{del_request.description or ''} | ОТКАЗАНО: {comment}"

    role_str = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=role_str,
        action="Отклонение заявки на удаление склада",
        details=f"Отклонена ликвидация склада ID {del_request.warehouse_id}. Документ: {del_request.document_type}"
    )
    db.add(log_entry)
    await db.commit()

    return Response(headers={"HX-Trigger": "closeModal, updateWarehouseLists, updateTaskCenter"})


@router.post("/archive-delete-request/{request_id}", response_class=HTMLResponse)
async def archive_delete_request(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.WAREHOUSE_KEEPER, UserRole.SUPER_ADMIN]))
):
    """Архивация отклонённой заявки пользователем (кнопка 'Прочитано' в Таск-центре)"""
    del_request = await db.get(WarehouseDeleteRequest, request_id)
    if not del_request:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заявка не найдена")

    del_request.status = "archived"
    await db.commit()

    return Response(headers={"HX-Trigger": "updateWarehouseLists"})
    
@router.post("/request-restore", response_class=HTMLResponse)
async def create_restore_request(
    warehouse_id: int = Form(...),
    description: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Создание заявки на восстановление склада из архива и отправка в Центр Задач"""
    new_request = WarehouseDeleteRequest(
        warehouse_id=warehouse_id,
        document_type="RESTORE_WAREHOUSE",
        description=description,
        status="pending",
        requester_id=current_user.id
    )
    db.add(new_request)
    await db.commit()

    return Response(headers={"HX-Trigger": "closeModal, updateTaskCenter"})


@router.get("/reject-modal/{request_id}", response_class=HTMLResponse)
async def get_reject_comment_modal(request: Request, request_id: int):
    """Открытие модального окна для ввода причины отклонения заявки"""
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_warehouse_reject_reason.html",
        context={"request": request, "request_id": request_id}
    )


@router.post("/approve-restore/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_restore(
    request: Request,
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Бухгалтерское/Административное согласование возвращения склада из архива через Сервис"""
    wh_service = WarehouseService(db)
    # Метод process_warehouse_restoration переводит склад в активные, пишет аудит и делает commit
    await wh_service.process_warehouse_restoration(request_id, current_user)
    
    return Response(headers={"HX-Trigger": "updateWarehouseLists, updateTaskCenter"})


@router.get("/archive-list-modal", response_class=HTMLResponse)
async def get_archive_warehouses_modal(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Открытие модального окна со списком архивных складов предприятия"""
    stmt = select(Warehouse).where(Warehouse.is_active == False).order_by(Warehouse.name)
    archived_warehouses = (await db.scalars(stmt)).all()

    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_warehouse_archive_list.html",
        context={"request": request, "archived_warehouses": archived_warehouses}
    )


@router.post("/approve-add/{request_id}", response_class=HTMLResponse)
async def approve_warehouse_creation(
    request_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]))
):
    """Бухгалтерское/Административное согласование и ФИЗИЧЕСКОЕ создание склада в системе"""
    add_request = await db.get(WarehouseDeleteRequest, request_id)
    if not add_request or add_request.status != "pending":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Заявка не найдена или уже обработана")

    try:
        raw_text = add_request.description.split(" | Обоснование:")[0]
        warehouse_name = raw_text.replace("ОТКРЫТИЕ_СКЛАДА: ", "").strip()
    except Exception:
        warehouse_name = f"Новый склад №{request_id}"

    # Физически создаем склад в PostgreSQL
    new_warehouse = Warehouse(name=warehouse_name, is_active=True)
    db.add(new_warehouse)
    await db.flush()  # Выделяем ID нового склада для маппинга

    # Перезаписываем виртуальный id=1 на настоящий сгенерированный ID
    add_request.warehouse_id = new_warehouse.id
    add_request.status = "approved"

    role_str = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)
    log_entry = AuditLog(
        user_id=current_user.id,
        operator_fio=f"{current_user.last_name} {current_user.first_name}",
        operator_role=role_str,
        action="Одобрение открытия склада",
        details=f"Утверждена организация нового склада «{warehouse_name}» (Присвоен ID: {new_warehouse.id})."
    )
    db.add(log_entry)
    await db.commit()

    return Response(headers={"HX-Trigger": "updateWarehouseLists, updateTaskCenter"})