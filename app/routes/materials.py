from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response, status
# from fastapi.templating import Jinja2Templates
from sqlalchemy.ext.asyncio import AsyncSession # Импортируем асинхронную сессию
from sqlalchemy import select
from app.core.database import get_db
from app.repositories.material import MaterialRepository
from app.models.warehouse import Warehouse, Stock, MaterialTransaction
from app.core.templates import templates
from app.routes.auth import get_current_user
from app.models.company import UserRole

router = APIRouter(prefix="/materials", tags=["Materials"])
# templates = Jinja2Templates(directory="app/templates")

@router.get("/")
async def list_materials(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user)    
):
    repo = MaterialRepository(db)
    all_materials = await repo.get_all() 
    
    # Получаем список всех складов для формы добавления
    result = await db.execute(select(Warehouse))
    all_warehouses = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="materials.html",
        context={
            "user": user,
            "materials": all_materials, 
            "warehouses": all_warehouses  # Передаем склады в шаблон
        }
    )
    
@router.post("/add")
async def add_material(
    request: Request,
    name: str = Form(...),
    unit: str = Form(...),
    quantity: float = Form(...),
    min_stock: float = Form(...),
    warehouse_id: int = Form(...), # Получаем ID из формы
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user)
):
    repo = MaterialRepository(db)
    
    # if user.role not in [UserRole.ADMIN, UserRole.MANAGER]:
        # raise HTTPException(
            # status_code=status.HTTP_403_FORBIDDEN, 
            # detail="У вас нет прав для добавления материалов"
        # )
    
    if user.role != UserRole.ADMIN and user.role != UserRole.MANAGER:
        # Если это HTMX запрос, можно вернуть ошибку, которую увидит пользователь
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"message": "У вас нет прав для добавления товаров."}
        )
        
    # Теперь вызываем специальный метод, который раскидает данные по таблицам
    await repo.create_with_stock({
        "name": name, 
        "unit": unit, 
        "min_stock": min_stock,
        "quantity": quantity  # Это число уйдет в таблицу Stock
    }, warehouse_id=warehouse_id)
    
    # Получаем обновленный список (уже с подгруженными складами благодаря selectinload)
    materials_list = await repo.get_all()
    
    return templates.TemplateResponse(
        request=request, # Явно указываем имя аргумента
        name="partials/materials_list.html",
        context={"materials": materials_list} # Контекст отдельно
    )
    
@router.delete("/delete/{material_id}")
async def delete_material(
    material_id: int, 
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user) # Защищаем
):
    
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Только админ может удалять")
    
    repo = MaterialRepository(db)
    # Добавляем await для удаления
    success = await repo.delete(material_id)
    if success:
        return Response(status_code=200)
    return Response(status_code=404)
    
@router.get("/search")
async def search_materials(request: Request, search: str = "", db: AsyncSession = Depends(get_db)):
    repo = MaterialRepository(db)
    # Здесь ты уже правильно использовал await
    filtered_materials = await repo.search(search)
    
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
        context={"materials": filtered_materials}
    )
    
# 1. Показать форму (GET)
# Для маленькой кнопки (перемещение между складами)
@router.get("/transfer/{material_id}")
async def get_transfer_form(material_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    repo = MaterialRepository(db)
    material = await repo.get_by_id(material_id) # Убедись, что get_by_id подгружает stocks
    
    # Получаем все склады для выбора "Куда переместить"
    wh_result = await db.execute(select(Warehouse))
    all_warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_transfer.html",
        context={"material": material, "all_warehouses": all_warehouses}
    )

# 2. Обработать перемещение (POST)
@router.post("/transfer/{material_id}")
async def process_transfer(
    request: Request,
    material_id: int, 
    from_warehouse_id: int = Form(...),
    to_warehouse_id: int = Form(...),
    amount: float = Form(...),
    db: AsyncSession = Depends(get_db),
    user = Depends(get_current_user) # Защищаем
):
    
    if user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Только кладовщик может удалять")
    
    repo = MaterialRepository(db)
    
    try:
        await repo.transfer_stock(material_id, from_warehouse_id, to_warehouse_id, amount)
    except ValueError as e:
        # МАГИЯ ТУТ: Мы возвращаем ошибку и меняем цель на лету через заголовок
        return templates.TemplateResponse(
            request=request,
            name="partials/error_message.html",
            context={"message": str(e)},
            headers={"HX-Retarget": "#transfer-error"} # Перенаправляем ответ в модалку
        )

    # Если всё хорошо, цель останется прежней (#materials-grid)
    materials = await repo.get_all()
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
        context={"materials": materials},
        headers={"HX-Trigger": "closeModal"}
    )
    
    
 # Для большой кнопки (Пополнить / Переместить)   
@router.get("/add-stock/{material_id}")
async def get_add_stock_form(material_id: int, request: Request, db: AsyncSession = Depends(get_db)):
    repo = MaterialRepository(db)
    material = await repo.get_by_id(material_id)
    
    # Получаем список складов для выбора
    wh_result = await db.execute(select(Warehouse))
    warehouses = wh_result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_add_stock.html",
        context={"material": material, "warehouses": warehouses}
    )
    
@router.post("/add-stock/{material_id}")
async def process_add_stock(
    request: Request, 
    material_id: int,
    warehouse_id: int = Form(...),
    amount: float = Form(...),
    db: AsyncSession = Depends(get_db)
):
    repo = MaterialRepository(db)
    # Выполняем пополнение
    await repo.add_stock(material_id, warehouse_id, amount)
    # Получаем обновленный список всех материалов
    materials = await repo.get_all()
    
    return templates.TemplateResponse(
        request=request,               # Передаем реальный request
        name="partials/materials_list.html",
        context={"materials": materials},
        headers={"HX-Trigger": "closeModal"} # Чтобы модалка закрылась сама
    )
    
# 1. Показать форму создания склада в модалке
@router.get("/warehouses/new")
async def new_warehouse_form(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_warehouse_add.html",
        context={}
    )

# 2. Обработать создание склада
@router.post("/warehouses/add")
async def add_warehouse(
    request: Request,
    name: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    new_wh = Warehouse(name=name)
    db.add(new_wh)
    await db.commit()
    
    # После добавления склада просто перезагрузим страницу, 
    # чтобы он появился во всех списках
    return Response(headers={"HX-Refresh": "true"})