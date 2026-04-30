from fastapi import APIRouter, Depends, Request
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