# app\routes\system\tasks.py
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Абсолютные чистые импорты из доменной архитектуры v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import Employee, UserRole, TaskStatus, ProjectType
from app.repositories import ProjectRepository
from app.services import TaskService

router = APIRouter(prefix="/pto/tasks", tags=["Канбан Задачи (ПТО)"])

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


@router.post("/{task_id}/move", response_class=HTMLResponse)
async def move_task_status(
    task_id: int,
    request: Request,
    target_status: str = Form(...),
    db: AsyncSession = Depends(get_db),
    user: Employee = Depends(role_required(ALLOWED_PTO_ROLES))
):
    """Перемещение карточки задачи между колонками Канбан-доски в реальном времени (HTMX)"""
    try:
        status_enum = TaskStatus[target_status]
    except KeyError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Невалидный статус задачи")

    # СТРОГИЙ ФИКС: Вызываем выделенный, очищенный TaskService вместо старого ProjectService
    task_service = TaskService(db)
    project_repo = ProjectRepository(db)
    
    # Обновление и commit транзакции полностью инкапсулированы внутри сервиса
    task = await task_service.move_task_status(task_id=task_id, new_status=status_enum)

    # Перерендериваем всю Канбан-доску с обновленными связями через репозиторий
    project = await project_repo.get_project_board_data(task.project_id)
    
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/kanban_board.html",
        context={
            "request": request, 
            "project": project, 
            "kanban_columns": get_kanban_columns_by_type(project.project_type), 
            "current_user": user
        }
    )