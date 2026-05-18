import os
import anyio
from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user, role_required
from app.models.company import Employee, UserRole
from app.models.warehouse import Warehouse, Stock, MaterialTransaction
from app.repositories.material import MaterialRepository

router = APIRouter(prefix="/materials", tags=["Materials"])

# Глобальный пул ролей, имеющих доступ к складскому терминалу ERP
ALLOWED_WAREHOUSE_ROLES = [
    UserRole.SUPER_ADMIN,
    UserRole.CHIEF_ENGINEER,
    UserRole.WAREHOUSE_KEEPER,
    UserRole.SUPPLY_OFFICER,
    UserRole.PRODUCTION_MASTER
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
    result = await db.execute(select(Warehouse).order_by(Warehouse.name))
    all_warehouses = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="materials.html",
        context={
            "request": request,
            "user": user,
            "materials": all_materials, 
            "warehouses": all_warehouses
        }
    )
    
@router.post("/add", response_class=HTMLResponse)
async def add_material(
    request: Request,
    name: str = Form(...),
    unit: str = Form(...),
    quantity: float = Form(...),
    min_stock: float = Form(...),
    warehouse_id: int = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    # Жесткая проверка прав: создавать номенклатуру могут только админы, кладовщики и снабженцы
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "У вас нет прав для добавления новых ТМЦ."},
            headers={"HX-Retarget": "#warehouse-error-container"} # Направляем в контейнер ошибок формы
        )
        
    repo = MaterialRepository(db)
    await repo.create_with_stock({
        "name": name, 
        "unit": unit, 
        "min_stock": min_stock,
        "quantity": quantity  
    }, warehouse_id=warehouse_id)
    
    # Возвращаем обновленный список с обязательной передачей пользователя для предотвращения MissingGreenlet/UndefinedError
    materials_list = await repo.get_all()
    return templates.TemplateResponse(
        request=request, 
        name="partials/materials_list.html",
        context={"request": request, "materials": materials_list, "user": user},
        headers={"HX-Trigger": "closeModal"} # Сигнализируем JS закрыть окно добавления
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
        context={"request": request, "materials": filtered_materials, "user": user}
    )
    
@router.get("/transfer/{material_id}", response_class=HTMLResponse)
async def get_transfer_form(
    material_id: int, 
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_WAREHOUSE_ROLES))
):
    repo = MaterialRepository(db)
    material = await repo.get_by_id(material_id)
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
    # Межскладские переводы заблокированы для роли WORKER и сторонних служб
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.PRODUCTION_MASTER]:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "Недостаточно прав для проведения внутренних перемещений."},
            headers={"HX-Retarget": "#transfer-error"}
        )
        
    if from_warehouse_id == to_warehouse_id:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "Склад списания и склад зачисления не могут совпадать."},
            headers={"HX-Retarget": "#transfer-error"}
        )
    
    repo = MaterialRepository(db)
    try:
        await repo.transfer_stock(material_id, from_warehouse_id, to_warehouse_id, amount)
    except ValueError as e:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": str(e)},
            headers={"HX-Retarget": "#transfer-error"} 
        )

    materials = await repo.get_all()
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
    repo = MaterialRepository(db)
    material = await repo.get_by_id(material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Номенклатура не найдена")
    
    wh_result = await db.execute(select(Warehouse).order_by(Warehouse.name))
    warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_add_stock.html",
        context={
            "request": request,
            "material": material, 
            "warehouses": warehouses,
            "user": user
        }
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
    # Пополнять остатки могут только админы, кладовщики и снабженцы
    if user.role not in [UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER, UserRole.SUPPLY_OFFICER]:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "Недостаточно прав для оприходования ТМЦ."},
            headers={"HX-Retarget": "#add-stock-error"}
        )

    if amount <= 0:
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"request": request, "message": "Количество для оприходования должно быть строго больше нуля."},
            headers={"HX-Retarget": "#add-stock-error"}
        )

    repo = MaterialRepository(db)
    # Проводим транзакцию пополнения
    await repo.add_stock(material_id, warehouse_id, amount)
    
    # КРИТИЧЕСКИЙ ФИКС: Передаем user в контекст, чтобы шаблон не упал на проверке прав
    materials = await repo.get_all()
    return templates.TemplateResponse(
        request=request,               
        name="partials/materials_list.html",
        context={"request": request, "materials": materials, "user": user},
        headers={"HX-Trigger": "closeModal"} 
    )
    
@router.get("/warehouses/new", response_class=HTMLResponse)
async def new_warehouse_form(
    request: Request,
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_add.html",
        context={"request": request, "user": user}
    )

@router.post("/warehouses/add")
async def add_warehouse(
    name: str = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.WAREHOUSE_KEEPER]))
):
    new_wh = Warehouse(name=name)
    db.add(new_wh)
    await db.commit()
    
    # Полная перезагрузка страницы для обновления списков во всех интерфейсах ТМЦ
    return Response(headers={"HX-Refresh": "true"})
    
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
        context={"request": request, "material": material, "user": user}
    )
    
@router.post("/remove-stock/{material_id}", response_class=HTMLResponse)
async def process_remove_stock(
    request: Request, 
    material_id: int,
    warehouse_id: int = Form(...),
    amount: float = Form(...),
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

    repo = MaterialRepository(db)
    try:
        await repo.remove_stock(material_id, warehouse_id, amount)
    except ValueError as e:
        return templates.TemplateResponse(
            request=request, name="partials/error_message.html",
            context={"request": request, "message": str(e)},
            headers={"HX-Retarget": "#remove-stock-error"}
        )

    materials = await repo.get_all()
    return templates.TemplateResponse(
        request=request,               
        name="partials/materials_list.html",
        context={"request": request, "materials": materials, "user": user},
        headers={"HX-Trigger": "closeModal"} 
    )