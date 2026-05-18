import os
import anyio
from datetime import datetime
from fastapi import APIRouter, Depends, Request, Form, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user, role_required
from app.models.company import Employee, UserRole
from app.models.project_tasks import Project, Task, TaskStatus, ProjectFile, FileCategory, ProjectType
from app.repositories.project import ProjectRepository, TaskRepository
from app.services.file_storage import save_file_to_external_storage

router = APIRouter(prefix="/pto", tags=["Projects & Tasks"])

ALLOWED_PTO_ROLES = [
    UserRole.SUPER_ADMIN, 
    UserRole.CHIEF_ENGINEER, 
    UserRole.PTO_HEAD, 
    UserRole.PTO_ENGINEER, 
    UserRole.PRODUCTION_MASTER
]

def get_kanban_columns_by_type(project_type: ProjectType) -> list[TaskStatus]:
    if project_type == ProjectType.CONSTRUCTION:
        return [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.REVIEW, TaskStatus.DONE]
    elif project_type == ProjectType.SAFETY:
        return [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.REVIEW, TaskStatus.DONE]
    else:
        return [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.DONE]

@router.get("/tasks", response_class=HTMLResponse)
async def list_projects_page(
    request: Request, 
    db: AsyncSession = Depends(get_db), 
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    repo = ProjectRepository(db)
    projects = await repo.get_all_with_tasks() 
    return templates.TemplateResponse(
        request=request, 
        name="projects/projects_list.html", 
        context={"user": user, "projects": projects}
    )

@router.post("/projects/create")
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
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.CHIEF_ENGINEER, UserRole.PTO_HEAD]))
):
    parsed_deadline = datetime.strptime(deadline, "%Y-%m-%d").date() if deadline else None
    parsed_contract_date = datetime.strptime(contract_date, "%Y-%m-%d").date() if contract_date else None
    
    new_project = Project(
        name=name,
        project_type=ProjectType[project_type],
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
    repo = ProjectRepository(db)
    project = await repo.get_project_board_data(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Объект не найден")
        
    return templates.TemplateResponse(
        request=request,
        name="projects/project_view.html",
        context={
            "user": user, 
            "project": project,
            "file_categories": FileCategory,
            "kanban_columns": get_kanban_columns_by_type(project.project_type)
        }
    )

@router.post("/projects/{project_id}/upload-file")
async def upload_project_file(
    project_id: int, 
    request: Request, 
    category: str = Form(...), 
    file: UploadFile = File(...), 
    db: AsyncSession = Depends(get_db), 
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    repo = ProjectRepository(db)
    project = await repo.get_project_board_data(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Объект не найден")

    try:
        cat_enum = FileCategory[category]
    except KeyError:
        raise HTTPException(status_code=400, detail="Неверная категория")

    target_path, file_size = await save_file_to_external_storage(project.id, project.name, category, file)
    await repo.add_project_file(os.path.basename(target_path), str(target_path), file_size, cat_enum, project_id)
    
    updated_project = await repo.get_project_board_data(project_id)
    return templates.TemplateResponse(
        request=request, 
        name="partials/project_files_list.html",
        context={"project": updated_project, "current_category": cat_enum, "file_categories": FileCategory}
    )

@router.delete("/projects/files/{file_id}")
async def delete_project_file(
    file_id: int, 
    request: Request, 
    db: AsyncSession = Depends(get_db), 
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    repo = ProjectRepository(db)
    file_obj = await repo.get_file_by_id(file_id)
    if not file_obj:
        raise HTTPException(status_code=404, detail="Файл не найден")
        
    p_id, cat_enum = file_obj.project_id, file_obj.category
    if os.path.exists(file_obj.file_path):
        await anyio.to_thread.run_sync(os.remove, file_obj.file_path)

    await repo.delete_project_file(file_obj)
    updated_project = await repo.get_project_board_data(p_id)
    return templates.TemplateResponse(
        request=request, 
        name="partials/project_files_list.html",
        context={"project": updated_project, "current_category": cat_enum, "file_categories": FileCategory}
    )

@router.post("/tasks/{task_id}/move", response_class=HTMLResponse)
async def move_task_status(
    task_id: int, 
    request: Request, 
    target_status: str = Form(...), 
    db: AsyncSession = Depends(get_db), 
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    t_repo = TaskRepository(db)
    p_repo = ProjectRepository(db)
    
    task = await t_repo.update_status(task_id, TaskStatus[target_status])
    if not task:
        raise HTTPException(status_code=404, detail="Задача не найдена")
        
    project = await p_repo.get_project_board_data(task.project_id)
    return templates.TemplateResponse(
        request=request, 
        name="partials/kanban_board.html",
        context={"project": project, "kanban_columns": get_kanban_columns_by_type(project.project_type), "user": user}
    )

@router.get("/projects/new-modal", response_class=HTMLResponse)
async def get_new_project_modal(
    request: Request, 
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN, UserRole.CHIEF_ENGINEER, UserRole.PTO_HEAD]))
):
    return templates.TemplateResponse(
        request=request, 
        name="partials/modal_project_add.html", 
        context={"project_types": ProjectType}
    )