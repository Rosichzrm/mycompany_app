import os
from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models.company import Employee, UserRole
from app.models.warehouse import Warehouse, Material
from app.repositories.material import MaterialRepository
from app.services.warehouse import WarehouseService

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

@router.get("/", response_class=HTMLResponse)
async def list_materials(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))    
):
    repo = MaterialRepository(db)
    all_materials = await repo.get_all() 
    
    # Получаем список всех складов для инициализации выпадающих списков
    result = await db.execute(select(Warehouse).where(Warehouse.is_active == True).order_by(Warehouse.name))
    all_warehouses = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="materials.html",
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
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "У вас нет прав для добавления новых ТМЦ."},
            headers={"HX-Retarget": "#warehouse-error-container"}
        )
        
    existing_material = await db.execute(select(Material).where(Material.name.ilike(name)))
    material_obj = existing_material.scalar_one_or_none()
    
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

    # Делегируем создание карточки вместе со стартовым остатком нашему Сервису
    wh_service = WarehouseService(db)
    await wh_service.create_material_with_initial_stock({
        "name": name, 
        "unit": unit, 
        "min_stock": min_stock,
        "quantity": quantity  
    }, warehouse_id=warehouse_id)
    
    repo = MaterialRepository(db)
    materials_list = await repo.get_all()
    return templates.TemplateResponse(
        request=request, 
        name="partials/materials_list.html",
        context={"request": request, "materials": materials_list, "current_user": user},
        headers={"HX-Trigger": "closeModal"}
    )

@router.delete("/delete/{material_id}")
async def delete_material(
    material_id: int, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    repo = MaterialRepository(db)
    success = await repo.delete(material_id)
    if success:
        await db.commit()  # Фиксируем удаление
        return Response(status_code=200)
    return Response(status_code=404)

@router.get("/search", response_class=HTMLResponse)
async def search_materials(
    request: Request, 
    search: str = "", 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    repo = MaterialRepository(db)
    filtered_materials = await repo.search(search)
    
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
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
    repo = MaterialRepository(db)
    material = await repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Номенклатура не найдена")
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_remove_stock.html",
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
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Недостаточно прав для списания ТМЦ."},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    if amount <= 0:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": "Количество должно быть больше нуля."},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    wh_service = WarehouseService(db)
    try:
        # Передаем управление сервису списания, который сделает commit и запишет лог аудита
        await wh_service.remove_material_stock(
            material_id=material_id,
            warehouse_id=warehouse_id,
            amount=amount,
            actor_user=user,
            act_number=act_number,
            reason=reason
        )
    except HTTPException as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": e.detail},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    repo = MaterialRepository(db)
    materials = await repo.get_all()
    
    return templates.TemplateResponse(
        request=request,               
        name="partials/materials_list.html",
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
    
