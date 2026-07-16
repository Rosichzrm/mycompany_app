# app\routes\system\projects.py
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, Request, Form, HTTPException, UploadFile, File, status
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

# Чистые доменные импорты из нашей единой структуры v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required, get_current_user
from app.models import Employee, UserRole, Project, ProjectFile, FileCategory, ProjectType, TaskStatus
from app.repositories import ProjectRepository
from app.services import ProjectService

router = APIRouter(prefix="/pto/projects", tags=["Строительные Проекты (ПТО)"])

ALLOWED_PTO_ROLES = [
    UserRole.SUPER_ADMIN,
    UserRole.CHIEF_ENGINEER,
    UserRole.PTO_HEAD,
    UserRole.PTO_ENGINEER,
    UserRole.PRODUCTION_MASTER
]


def get_kanban_columns_by_type(project_type: ProjectType) -> list[TaskStatus]:
    """Определяет жизненный цикл Канбан-борды в зависимости от специфики объекта контроля"""
    if project_type in [ProjectType.CONSTRUCTION, ProjectType.SAFETY]:
        return [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.REVIEW, TaskStatus.DONE]
    return [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.DONE]


@router.get("/tasks", response_class=HTMLResponse)
async def list_projects_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    """Главная страница со списком всех строительных объектов"""
    repo = ProjectRepository(db)
    projects = await repo.get_all_with_tasks()
    return templates.TemplateResponse(
        request=request,
        name="system/projects_list.html",
        context={"request": request, "current_user": user, "projects": projects}
    )


@router.post("/create")
async def create_project(
    name: str = Form(...),
    project_type: str = Form("CONSTRUCTION"),
    address: str = Form(None),
    description: str = Form(None),
    deadline: str = Form(None),
    contract_number: str = Form(None),
    contract_date: str = Form(None),
    contract_price: float = Form(None),
    db: AsyncSession = Depends(get_db),
    current_admin: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.CHIEF_ENGINEER, UserRole.PTO_HEAD]))
):
    """Создание нового проекта через репозиторий в рамках Unit of Work"""
    # ФИКС PYTHON 3.13+: Безопасный парсинг дат из форм
    parsed_deadline = datetime.strptime(deadline, "%Y-%m-%d").date() if deadline else None
    parsed_contract_date = datetime.strptime(contract_date, "%Y-%m-%d").date() if contract_date else None
    
    repo = ProjectRepository(db)
    project_data = {
        "name": name,
        "project_type": ProjectType[project_type],
        "address": address,
        "description": description,
        "deadline": parsed_deadline,
        "contract_number": contract_number,
        "contract_date": parsed_contract_date,
        "contract_price": contract_price,
        "status": "active"
    }

    await repo.create(project_data)
    await db.commit()  # Завершаем атомарную транзакцию создания объекта

    return Response(headers={"HX-Trigger": "closeModal, projectCreated"})


@router.get("/{project_id}/board", response_class=HTMLResponse)
async def get_project_board(
    project_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    """Отображение Канбан-доски конкретного объекта и его файловой карты"""
    repo = ProjectRepository(db)
    project = await repo.get_project_board_data(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Объект не найден")

    return templates.TemplateResponse(
        request=request,
        name="system/project_view.html",
        context={
            "request": request,
            "current_user": user,
            "project": project,
            "file_categories": FileCategory,
            "kanban_columns": get_kanban_columns_by_type(project.project_type)
        }
    )
@router.post("/{project_id}/upload-file")
async def upload_project_file(
    project_id: int,
    request: Request,
    category: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    """Безопасная загрузка исполнительной документации объекта через бизнес-сервис"""
    try:
        cat_enum = FileCategory[category]
    except KeyError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Неверная категория")

    project_service = ProjectService(db)
    # Сервис берет на себя сохранение на диск, транзакцию в БД и компенсирующее удаление при сбоях
    await project_service.upload_project_file(
        project_id=project_id,
        file_category=cat_enum,
        upload_file=file
    )

    repo = ProjectRepository(db)
    updated_project = await repo.get_project_board_data(project_id)
    
    return templates.TemplateResponse(
        request=request,
        name="system/partials/project_files_list.html",
        context={
            "request": request, 
            "project": updated_project, 
            "current_category": cat_enum, 
            "file_categories": FileCategory
        }
    )


@router.delete("/files/{file_id}")
async def delete_project_file(
    file_id: int,
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    """Каскадное удаление файла из БД и физического хранилища на диске"""
    repo = ProjectRepository(db)
    file_obj = await repo.get_file_by_id(file_id)
    if not file_obj:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Файл не найден")

    project_id = file_obj.project_id
    cat_enum = file_obj.category

    project_service = ProjectService(db)
    # Атомарное удаление с диска и очистка строки метаданных в PostgreSQL
    await project_service.delete_project_file(file_id=file_id)

    updated_project = await repo.get_project_board_data(project_id)
    
    return templates.TemplateResponse(
        request=request,
        name="system/partials/project_files_list.html",
        context={
            "request": request, 
            "project": updated_project, 
            "current_category": cat_enum, 
            "file_categories": FileCategory
        }
    )


@router.get("/new-modal", response_class=HTMLResponse)
async def get_new_project_modal(
    request: Request,
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.CHIEF_ENGINEER, UserRole.PTO_HEAD]))
):
    """Получение разметки модального окна добавления нового строительного объекта"""
    return templates.TemplateResponse(
        request=request,
        name="system/partials/modal_project_add.html",
        context={"request": request, "project_types": ProjectType}
    )