from fastapi import APIRouter, Depends, Request, Form, HTTPException, Response
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.repositories.material import MaterialRepository

router = APIRouter(prefix="/materials", tags=["Materials"])
templates = Jinja2Templates(directory="app/templates")

@router.get("/")
async def list_materials(request: Request, db: Session = Depends(get_db)):
    repo = MaterialRepository(db)
    all_materials = repo.get_all()
    return templates.TemplateResponse(
        request=request,
        name="materials.html",
        context={"materials": all_materials} # Теперь данные идут из БД
    )
    
@router.post("/add")
async def add_material(
    request: Request,
    name: str = Form(...),
    unit: str = Form(...),
    quantity: float = Form(...),
    min_stock: float = Form(...),
    db: Session = Depends(get_db)
):
    repo = MaterialRepository(db)
    repo.create({
        "name": name, 
        "unit": unit, 
        "quantity": quantity, 
        "min_stock": min_stock
    })
    
    # Получаем обновленный список
    materials_list = repo.get_all()
    
    # Возвращаем ТОЛЬКО фрагмент списка для HTMX (partials)
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
        context={"materials": materials_list}
    )
    
@router.delete("/delete/{material_id}")
async def delete_material(material_id: int, db: Session = Depends(get_db)):
    repo = MaterialRepository(db)
    success = repo.delete(material_id)
    if success:
        return Response(status_code=200) # Пустой ответ без кавычек
    return Response(status_code=404)
    
@router.get("/search")
async def search_materials(request: Request, search: str = "", db: Session = Depends(get_db)):
    repo = MaterialRepository(db)
    # Фильтруем данные в БД по подстроке
    filtered_materials = db.query(repo.model).filter(repo.model.name.ilike(f"%{search}%")).all()
    
    return templates.TemplateResponse(
        request=request,
        name="partials/materials_list.html",
        context={"materials": filtered_materials}
    )