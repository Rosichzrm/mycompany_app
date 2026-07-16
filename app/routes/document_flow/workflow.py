# app\routes\document_flow\workflow.py
from fastapi import APIRouter, Depends, Request, Form, HTTPException, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменной архитектуры v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required
from app.models import UserRole, Employee, AuditLog
from app.repositories import WorkflowRepository

# Роутер конструктора СЭД жестко защищен на уровне всего префикса для SUPER_ADMIN
router = APIRouter(
    prefix="/workflow", 
    tags=["Админка - Конструктор СЭД"],
    dependencies=[Depends(role_required([UserRole.SUPER_ADMIN]))]
)


@router.get("", response_class=HTMLResponse)
async def workflow_builder_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Точка входа в конструктор СЭД. Возвращает список всех действующих шаблонов."""
    repo = WorkflowRepository(db)
    templates_list = await repo.get_all_templates()
    roles = [role.value for role in UserRole]
    
    return templates.TemplateResponse(
        request=request,
        name="documents/workflow_builder.html",
        context={
            "request": request, 
            "current_user": current_user, 
            "templates_list": templates_list, 
            "roles": roles
        }
    )


@router.get("/add-step-row", response_class=HTMLResponse)
async def add_step_row(request: Request, index: int):
    """Служебный эндпоинт HTMX: возвращает чистую строку нового этапа в модальное окно."""
    roles = [role.value for role in UserRole]
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/workflow_step_row.html",
        context={"request": request, "index": index, "roles": roles}
    )


@router.post("/save", response_class=HTMLResponse)
async def save_template(
    request: Request,
    template_name: str = Form(...),
    doc_type: str = Form(...),
    assigned_role: list[str] = Form([]),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Бесшовно сохраняет маршрут и отдает обновленный HTML-фрагмент списка."""
    print(f"\n📥 [ПРИШЛА ФОРМА СЭД] Название: '{template_name}' | Тип: '{doc_type}'")
    print(f"📥 Массив ролей с фронтенда: {assigned_role}\n")
    
    repo = WorkflowRepository(db)
    fio = f"{current_user.last_name} {current_user.first_name}"
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    
    try:
        # 1. Репозиторий делает flush и генерирует цепочку, оставляя транзакцию открытой
        templates_list = await repo.create_template_with_steps(
            name=template_name,
            doc_type=doc_type,
            roles=assigned_role
        )
        
        # 2. Добавляем запись системного аудита в рамках ТОЙ ЖЕ открытой транзакции
        db.add(AuditLog(
            user_id=current_user.id,
            operator_fio=fio,
            operator_role=role,
            action="SED_TEMPLATE_CREATE",
            details=f"Создан новый шаблон маршрута '{template_name}' ({len(assigned_role)} эт.)"
        ))
        
        # 3. ЕДИНЫЙ ТОЧЕЧНЫЙ КОММИТ: Фиксируем все изменения за один проход в базу данных
        await db.commit()
        
    except Exception as e:
        await db.rollback()
        print(f"❌ [ОШИБКА СЭД] Не удалось сохранить шаблон: {e}")
        return HTMLResponse(
            content='<span class="text-danger small">Критическая ошибка при сохранении</span>',
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
        
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/template_list_refresh.html",
        context={"request": request, "templates_list": templates_list, "current_user": current_user}
    )
    
@router.get("/edit-modal/{template_id}", response_class=HTMLResponse)
async def get_edit_template_modal(
    request: Request,
    template_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Архитектурно тонкий роут: запрашивает данные заголовка и шагов через Репозиторий СЭД."""
    repo = WorkflowRepository(db)
    template, current_steps = await repo.get_template_with_steps(template_id)
    
    if not template:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Шаблон маршрута не найден")
        
    roles = [role.value for role in UserRole]
    
    return templates.TemplateResponse(
        request=request,
        name="documents/partials/modal_edit_workflow.html",
        context={
            "request": request,
            "template": template,
            "current_steps": current_steps,
            "roles": roles,
            "current_user": current_user
        }
    )


@router.post("/update/{template_id}", response_class=HTMLResponse)
async def update_template_route(
    request: Request,
    template_id: int,
    template_name: str = Form(...),
    doc_type: str = Form(...),
    assigned_role: list[str] = Form([]),  # Поймали измененный массив цепочки ролей
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Принимает измененный массив цепочки, обновляет PostgreSQL и логирует действие."""
    repo = WorkflowRepository(db)
    fio = f"{current_user.last_name} {current_user.first_name}"
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    
    try:
        # 1. Запускаем атомарную пересборку цепочки (в репозитории отрабатывает flush)
        templates_list = await repo.update_template_with_steps(
            template_id=template_id,
            name=template_name,
            doc_type=doc_type,
            roles=assigned_role
        )
        
        # 2. Добавляем запись аудита в рамках ТОЙ ЖЕ открытой транзакции
        db.add(AuditLog(
            user_id=current_user.id,
            operator_fio=fio,
            operator_role=role,
            action="SED_TEMPLATE_CHAIN_UPDATE",
            details=f"Пересобрана цепочка шагов для шаблона ID {template_id} ({len(assigned_role)} эт.)"
        ))
        
        # 3. ФИКСИРУЕМ ВСЕ ИЗМЕНЕНИЯ ЕДИНЫМ КОММИТОМ
        await db.commit()
        
    except Exception as e:
        await db.rollback()
        print(f"❌ [ОШИБКА ОБНОВЛЕНИЯ СЭД] Не удалось пересобрать шаблон ID {template_id}: {e}")
        return HTMLResponse(
            content='<span class="text-danger small">Критическая ошибка при обновлении маршрута</span>',
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
        
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/template_list_refresh.html",
        context={"request": request, "templates_list": templates_list, "current_user": current_user}
    )


@router.delete("/delete/{template_id}", response_class=HTMLResponse)
async def delete_template_route(
    request: Request,
    template_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Каскадно удаляет шаблон из PostgreSQL и мгновенно перерисовывает список на клиенте."""
    repo = WorkflowRepository(db)
    fio = f"{current_user.last_name} {current_user.first_name}"
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    
    try:
        # 1. Удаление в репозитории (выполняется flush)
        templates_list = await repo.delete_template(template_id)
        
        # 2. Логируем действие в ту же открытую транзакцию
        db.add(AuditLog(
            user_id=current_user.id,
            operator_fio=fio,
            operator_role=role,
            action="SED_TEMPLATE_DELETE",
            details=f"Каскадно удален шаблон маршрута СЭД ID {template_id} со всеми этапами"
        ))
        
        # 3. Фиксируем единым коммитом Unit of Work
        await db.commit()
        
    except Exception as e:
        await db.rollback()
        print(f"❌ [ОШИБКА УДАЛЕНИЯ СЭД] Не удалось удалить шаблон ID {template_id}: {e}")
        return HTMLResponse(
            content='<span class="text-danger small">Ошибка при удалении маршрута</span>',
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR
        )
        
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/template_list_refresh.html",
        context={"request": request, "templates_list": templates_list, "current_user": current_user}
    )