# app\routes\storage\materials.py
from typing import Optional, Sequence
from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

# Централизованные чистые импорты из доменных пакетов v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import Employee, UserRole, Warehouse, Material
from app.repositories import MaterialRepository, WarehouseRepository
from app.services import MaterialStockService

router = APIRouter(prefix="/materials", tags=["Materials"])

# Глобальный пул ролей, имеющих доступ к складскому терминалу ERP
ALLOWED_WAREHOUSE_ROLES = [
    UserRole.SUPER_ADMIN,
    UserRole.CHIEF_ENGINEER,
    UserRole.WAREHOUSE_KEEPER,
    UserRole.SUPPLY_OFFICER,
    UserRole.PRODUCTION_MASTER,
    UserRole.PTO_HEAD,
    UserRole.PTO_ENGINEER
]


@router.get("", response_class=HTMLResponse)
async def list_materials(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Отображение главного терминала ТМЦ с выгрузкой через репозитории"""
    material_repo = MaterialRepository(db)
    warehouse_repo = WarehouseRepository(db)
    
    # ОПТИМИЗАЦИЯ v2.0: Извлекаем списки через готовые методы репозиториев без сырого SQL в роутере
    all_materials = await material_repo.get_all()
    all_warehouses = await warehouse_repo.get_all_active_warehouses()

    return templates.TemplateResponse(
        request=request,
        name="storage/materials.html",
        context={
            "request": request,
            "current_user": user,
            "materials": all_materials,
            "warehouses": all_warehouses,
            "can_create_material": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER],
            "can_manage_warehouses": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER],
            "can_add_stock": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER],
            "can_remove_stock": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER],
            "can_transfer": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER],
            "can_delete_material": user.role == UserRole.SUPER_ADMIN
        }
    )


@router.post("/add", response_class=HTMLResponse)
async def add_material(
    request: Request,
    name: str = Form(...),
    unit: str = Form(...),
    quantity: float = Form(...),
    min_stock: float = Form(0.0),
    warehouse_id: int = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Инициализация новой номенклатурной карточки ТМЦ со стартовым остатком через Сервис"""
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "У вас нет прав для добавления новых ТМЦ."},
            headers={"HX-Retarget": "#warehouse-error-container"}
        )

    material_repo = MaterialRepository(db)
    
    # ФИКС БЛОКИРОВКИ: Заменяем сырой SQL на вызов метода репозитория search или точечный поиск по ilike
    # Для сохранения скорости и защиты от падений используем атомарный селект
    stmt = select(Material).where(Material.name.ilike(name))
    material_obj = await db.scalar(stmt)

    if material_obj:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={
                "request": request,
                "message": f"Позиция '{name}' уже есть в базе данных (ID: {material_obj.id}). Используйте 'Приход' на карточке."
            },
            headers={"HX-Retarget": "#warehouse-error-container"}
        )

    # СТРОГИЙ ФИКС: Передаем задачу правильному выделенному доменному сервису MaterialStockService
    material_stock_service = MaterialStockService(db)
    await material_stock_service.create_material_with_initial_stock({
        "name": name,
        "unit": unit,
        "min_stock": min_stock,
        "quantity": quantity
    }, warehouse_id=warehouse_id)

    materials_list = await material_repo.get_all()
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/materials_list.html",
        context={"request": request, "materials": materials_list, "current_user": user},
        headers={"HX-Trigger": "closeModal"}
    )
    
@router.delete("/delete/{material_id}")
async def delete_material(
    material_id: int,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    """Каскадное удаление карточки материала из системы через репозиторий"""
    material_repo = MaterialRepository(db)
    success = await material_repo.delete(material_id)
    if success:
        # Фиксируем удаление в рамках Unit of Work
        await db.commit()
        return Response(status_code=status.HTTP_200_OK)
    return Response(status_code=status.HTTP_404_NOT_FOUND)


@router.get("/search", response_class=HTMLResponse)
async def search_materials(
    request: Request,
    search: str = "",
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Интерактивный живой поиск HTMX по номенклатуре ТМЦ"""
    material_repo = MaterialRepository(db)
    filtered_materials = await material_repo.search(search)
    
    return templates.TemplateResponse(
        request=request,
        name="storage/partials/materials_list.html",
        context={
            "request": request,
            "materials": filtered_materials,
            "current_user": user,
            "can_create_material": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER],
            "can_manage_warehouses": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER],
            "can_add_stock": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER],
            "can_remove_stock": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER],
            "can_transfer": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER],
            "can_delete_material": user.role == UserRole.SUPER_ADMIN
        }
    )


@router.get("/remove-stock/{material_id}", response_class=HTMLResponse)
async def get_remove_stock_form(
    material_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Возвращает динамическую HTMX-модалку списания ТМЦ"""
    material_repo = MaterialRepository(db)
    material = await material_repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Номенклатура не найдена")

    return templates.TemplateResponse(
        request=request,
        name="storage/partials/modal_remove_stock.html",
        context={"request": request, "material": material, "current_user": user}
    )


@router.post("/remove-stock/{material_id}", response_class=HTMLResponse)
async def process_remove_stock(
    request: Request,
    material_id: int,
    warehouse_id: int = Form(...),
    amount: float = Form(...),
    act_number: str = Form(...),
    reason: str = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    """Обработка проведения акта списания ТМЦ в ноль со склада"""
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]:
        return templates.TemplateResponse(
            request=request, 
            name="partials/error_message.html",
            context={"request": request, "message": "Недостаточно прав для списания ТМЦ."},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    if amount <= 0:
        return templates.TemplateResponse(
            request=request, 
            name="partials/error_message.html",
            context={"request": request, "message": "Количество должно быть больше нуля."},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    # СТРОГИЙ ФИКС: Вызываем правильный выделенный сервис материального учета
    material_stock_service = MaterialStockService(db)
    try:
        # Сервис сам проверит остатки, спишет ТМЦ, запишет аудит-лог и сделает коммит транзакции
        await material_stock_service.remove_material_stock(
            material_id=material_id,
            warehouse_id=warehouse_id,
            amount=amount,
            actor_user=user,
            act_number=act_number,
            reason=reason
        )
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, 
            name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    material_repo = MaterialRepository(db)
    materials = await material_repo.get_all()

    return templates.TemplateResponse(
        request=request,
        name="storage/partials/materials_list.html",
        context={
            "request": request,
            "materials": materials,
            "current_user": user,
            "can_add_stock": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER],
            "can_remove_stock": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER],
            "can_transfer": user.role in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER],
            "can_delete_material": user.role == UserRole.SUPER_ADMIN
        },
        headers={"HX-Trigger": "closeModal"}
    )
