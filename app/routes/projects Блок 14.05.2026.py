import os
import shutil
from datetime import datetime
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status, UploadFile, File
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user, role_required
from app.models.company import Employee, UserRole
from app.models.project_tasks import Project, Task, TaskStatus, TaskPriority, ProjectFile, FileCategory, ProjectType
# Импортируем промышленный сервис сохранения файлов
from app.services.file_storage import save_file_to_external_storage

router = APIRouter(prefix="/pto", tags=["Projects & Tasks"])

BASE_STORAGE_PATH = os.getenv("EXTERNAL_UPLOAD_DIR", "E:/default_erp_storage")

ALLOWED_PTO_ROLES = [
    UserRole.SUPER_ADMIN, 
    UserRole.CHIEF_ENGINEER, 
    UserRole.PTO_HEAD, 
    UserRole.PTO_ENGINEER, 
    UserRole.PRODUCTION_MASTER
]

def get_project_folder_path(project: Project) -> str:
    """Формирует структурированное имя папки: 'ID.Имя_Объекта'"""
    # Очищаем имя от спецсимволов для безопасности файловой системы
    safe_name = "".join(c for c in project.name if c.isalnum() or c in (" ", "_", "-")).strip()
    folder_name = f"{project.id}. {safe_name}"
    return os.path.join(BASE_STORAGE_PATH, folder_name)

@router.get("/tasks", response_class=HTMLResponse)
async def list_projects_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    result = await db.execute(
        select(Project)
        .options(selectinload(Project.tasks))
        .order_by(Project.id.desc())
    )
    projects = result.scalars().all()
    
    return templates.TemplateResponse(
        request=request,
        name="projects/projects_list.html",
        context={
            "user": user,
            "projects": projects
        }
    )

@router.post("/projects/create")
async def create_project(
    request: Request,
    name: str = Form(...),
    project_type: ProjectType = Form(ProjectType.CONSTRUCTION), # Передаем тип объекта из формы
    address: str = Form(None),
    description: str = Form(None),
    deadline: str = Form(None),
    contract_number: str = Form(None),
    contract_date: str = Form(None),
    contract_price: float = Form(None),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.CHIEF_ENGINEER, UserRole.PTO_HEAD]))
):
    parsed_deadline = datetime.strptime(deadline, "%Y-%m-%d").date() if deadline else None
    parsed_contract_date = datetime.strptime(contract_date, "%Y-%m-%d").date() if contract_date else None
    
    new_project = Project(
        name=name,
        project_type=project_type,
        address=address,
        description=description,
        deadline=parsed_deadline,
        contract_number=contract_number,
        contract_date=parsed_contract_date,
        contract_price=contract_price,
        status="active"
    )
    db.add(new_project)
    await db.commit()
    return Response(headers={"HX-Refresh": "true"})
    
@router.get("/projects/{project_id}/board", response_class=HTMLResponse)
async def get_project_board(
    project_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    # Избегаем MissingGreenlet: явно подгружаем задачи и файлы проекта
    stmt = (
        select(Project)
        .options(selectinload(Project.tasks), selectinload(Project.files))
        .where(Project.id == project_id)
    )
    result = await db.execute(stmt)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Объект не найден")
        
    return templates.TemplateResponse(
        request=request,
        name="projects/project_view.html",
        context={
            "user": user, 
            "project": project,
            "file_categories": FileCategory # Пробрасываем Enum для отрисовки вкладок
        }
    )
   
@router.post("/projects/{project_id}/upload-file", response_class=HTMLResponse)
async def upload_project_file(
    project_id: int,
    request: Request,
    category: FileCategory = Form(...), # Строго принимаем категорию вкладки из ТЗ
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    # Получаем проект для извлечения его имени (нужно для названия папки на диске)
    stmt = select(Project).where(Project.id == project_id).options(selectinload(Project.files))
    result = await db.execute(stmt)
    project = result.scalar_one_or_none()
    if not project:
        raise HTTPException(status_code=404, detail="Объект не найден")

    # Вызываем защищенный неблокирующий сервис сохранения (Шаг 2 ТЗ)
    saved_path, file_size = await save_file_to_external_storage(
        project_id=project.id,
        project_name=project.name,
        file_category=category.name, # Передаем строковое имя ('CONTRACT', 'SAFETY' и т.д.)
        upload_file=file
    )
        
    # Сохраняем запись в СУБД с заполнением всех полей новой модели
    new_file = ProjectFile(
        filename=os.path.basename(saved_path),
        file_path=str(saved_path),
        file_size=file_size,
        category=category,
        project_id=project_id
    )
    db.add(new_file)
    await db.commit()
    
    # Синхронизируем состояние файлов в сессии для корректного рендеринга макроса
    await db.refresh(project, ["files"])
    
    # Возвращаем HTMX только парциальный шаблон списка файлов конкретной вкладки
    return templates.TemplateResponse(
        request=request,
        name="partials/project_files_list.html",
        context={
            "project": project, 
            "current_category": category
        }
    )
    
@router.get("/projects/new-modal", response_class=HTMLResponse)
async def get_new_project_modal(
    request: Request,
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.CHIEF_ENGINEER, UserRole.PTO_HEAD]))
):
    return templates.TemplateResponse(
        request=request,
        name="partials/modal_project_add.html",
        context={"project_types": ProjectType} # Передаем типы для генерации <select> в форме
    )