# app\routes\storage\stocks.py
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменной архитектуры v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import Employee, UserRole
from app.repositories import MaterialRepository, WarehouseRepository
from app.services import MaterialStockService

router = APIRouter(prefix="/warehouses/stocks", tags=["Учет остатков ТМЦ"])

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
    """Получение формы внутреннего перемещения (ТОРГ-13) для модального окна"""
    mat_repo = MaterialRepository(db)
    wh_repo = WarehouseRepository(db)
    
    material = await mat_repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Номенклатура не найдена")
    
    # ОПТИМИЗАЦИЯ v2.0: Извлекаем активные склады через доменный репозиторий без сырого SQL
    all_warehouses = await wh_repo.get_all_active_warehouses()
    
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_transfer.html",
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
    """Обработка межскладского перемещения ТМЦ через выделенный Сервис"""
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

    # СТРОГИЙ ФИКС: Передаем задачу правильному операционному сервису ТМЦ
    material_stock_service = MaterialStockService(db)
    try:
        await material_stock_service.transfer_material(material_id, from_warehouse_id, to_warehouse_id, amount)
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#transfer-error"}
        )

    mat_repo = MaterialRepository(db)
    materials = await mat_repo.get_all()
    
    can_add = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]
    can_remove = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]
    
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/materials_list.html",
        context={"request": request, "materials": materials, "current_user": user, "can_add_stock": can_add, "can_remove_stock": can_remove},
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
    wh_repo = WarehouseRepository(db)
    
    material = await mat_repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Номенклатура не найдена")
    
    warehouses = await wh_repo.get_all_active_warehouses()
    
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_add_stock.html",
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
    """Проведение оприходования ТМЦ через операционный сервис ТМЦ"""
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

    # СТРОГИЙ ФИКС: Вызываем специализированный сервис MaterialStockService вместо старого монолита
    material_stock_service = MaterialStockService(db)
    try:
        await material_stock_service.add_material_stock(material_id, warehouse_id, amount)
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#add-stock-error"}
        )

    mat_repo = MaterialRepository(db)
    materials = await mat_repo.get_all()
    
    can_add = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]
    can_remove = user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]
    
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/materials_list.html",
        context={"request": request, "materials": materials, "current_user": user, "can_add_stock": can_add, "can_remove_stock": can_remove},
        headers={"HX-Trigger": "closeModal"}
    )