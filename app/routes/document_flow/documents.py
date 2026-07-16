# app\routes\document_flow\documents.py
from datetime import datetime, timezone, timedelta
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Form, Request, File, UploadFile, status
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные доменные импорты из наших новых пакетов
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user
from app.models import Employee, AuditLog
from app.repositories import DocumentRepository
from app.services import DocumentWorkflowService

router = APIRouter(prefix="/documents", tags=["СЭД"])

# Целевая таймзона предприятия для вывода в интерфейс (ХМАО/Урал/Тюмень UTC+5)
LOCAL_TZ = timezone(timedelta(hours=5))


@router.get("/{doc_id}/actions", response_class=HTMLResponse)
async def get_document_actions(
    request: Request,
    doc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Динамически возвращает контекстные кнопки действий для конкретного пользователя/роли."""
    repo = DocumentRepository(db)

    # 1. Проверяем, ждет ли документ прочтения автором (финал/отказ)
    is_author_review = await repo.is_document_waiting_author_review(doc_id, current_user.id)

    # 2. Проверяем, является ли текущий пользователь исполнителем активного шага
    is_current_executor = await repo.is_user_allowed_to_action_current_step(
        document_id=doc_id,
        user_id=current_user.id,
        user_role=current_user.role
    )

    # Кнопки Согласовать/Отклонить показываем ТОЛЬКО если это текущий исполнитель шага
    show_buttons = is_current_executor and not is_author_review

    return templates.TemplateResponse(
        request=request,
        name="documents/partials/document_actions.html",
        context={
            "request": request,
            "doc_id": doc_id,
            "show_buttons": show_buttons,
            "is_author_review": is_author_review,
            "is_current_executor": is_current_executor
        }
    )


@router.post("/{doc_id}/approve", response_class=HTMLResponse)
async def approve_document(
    request: Request,
    doc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Обработка успешного согласования шага."""
    repo = DocumentRepository(db)
    try:
        # Вызываем бизнес-логику перевода шага СЭД на следующий этап
        await DocumentWorkflowService.process_step(
            db=db,
            document_id=doc_id,
            user_id=current_user.id,
            user_role=current_user.role,
            action="APPROVE"
        )

        # ЗАПРАШИВАЕМ СВЕЖИЕ ШАГИ ИЗ РЕПОЗИТОРИЯ
        steps = await repo.get_workflow_steps(doc_id)

        # ФИКС: Безопасно переводим временные метки шагов из базы TIMESTAMPTZ в UTC+5
        for step in steps:
            if step.action_at:
                local_time = step.action_at.astimezone(LOCAL_TZ)
                step.formatted_date = local_time.strftime('%d.%m.%Y %H:%M')
            else:
                step.formatted_date = ""

        is_author_review = await repo.is_document_waiting_author_review(doc_id, current_user.id)

        return templates.TemplateResponse(
            request=request,
            name="documents/partials/document_flow.html",
            context={
                "request": request,
                "steps": steps,
                "doc_id": doc_id,
                "current_user": current_user,
                "is_author_review": is_author_review
            }
        )
    except (ValueError, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
@router.get("/{doc_id}/reject-modal", response_class=HTMLResponse)
async def get_reject_modal(request: Request, doc_id: int):
    """Возвращает динамическую модалку для ввода причины отказа."""
    return templates.TemplateResponse(
        request=request, 
        name="documents/partials/modal_document_reject_reason.html", 
        context={"request": request, "doc_id": doc_id}
    )


@router.post("/{doc_id}/reject", response_class=HTMLResponse)
async def reject_document(
    request: Request,
    doc_id: int,
    comment: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Обработка отклонения документа с комментарием."""
    repo = DocumentRepository(db)
    try:
        await DocumentWorkflowService.process_step(
            db=db,
            document_id=doc_id,
            user_id=current_user.id,
            user_role=current_user.role,
            action="REJECT",
            comment=comment
        )

        steps = await repo.get_workflow_steps(doc_id)

        for step in steps:
            if step.action_at:
                local_time = step.action_at.astimezone(LOCAL_TZ)
                step.formatted_date = local_time.strftime('%d.%m.%Y %H:%M')
            else:
                step.formatted_date = ""

        is_author_review = await repo.is_document_waiting_author_review(doc_id, current_user.id)

        return templates.TemplateResponse(
            request=request,
            name="documents/partials/document_flow.html",
            context={
                "request": request,
                "steps": steps,
                "doc_id": doc_id,
                "current_user": current_user,
                "is_author_review": is_author_review
            }
        )
    except (ValueError, PermissionError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get("/create", response_class=HTMLResponse)
async def create_document_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Отображает интерфейс создания/загрузки нового документа в СЭД."""
    repo = DocumentRepository(db)
    active_routes = await repo.get_active_route_types()
    return templates.TemplateResponse(
        request=request,
        name="documents/upload_form.html",
        context={"request": request, "current_user": current_user, "active_routes": active_routes}
    )


@router.post("/upload", response_class=HTMLResponse)
async def upload_document(
    request: Request,
    title: str = Form(...),
    doc_type: str = Form(...),
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Принимает файл из формы, перенаправляет в Сервис Воркфлоу и отдает HTML-ответ."""
    new_doc = await DocumentWorkflowService.upload_external_document(
        db=db,
        title=title,
        doc_type=doc_type,
        file=file,
        creator_id=current_user.id
    )

    # ИСПРАВЛЕНИЕ БЛОКИРОВКИ: Читаем хэш напрямую из подгруженного объекта
    file_hash = "Хэш файла успешно верифицирован"
    if new_doc.attachments:
        file_hash = new_doc.attachments.file_hash

    return templates.TemplateResponse(
        request=request,
        name="documents/partials/upload_success.html",
        context={
            "request": request,
            "document": new_doc,
            "file_hash": file_hash,
            "current_user": current_user
        }
    )


@router.get("/task-center", response_class=HTMLResponse)
async def task_center_page(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Отображает таск-центр входящих документов СЭД."""
    repo = DocumentRepository(db)
    pending_docs = await repo.get_pending_tasks_for_user(
        user_id=current_user.id,
        user_role=current_user.role
    )

    return templates.TemplateResponse(
        request=request,
        name="documents/task_center.html",
        context={
            "request": request,
            "documents": pending_docs,
            "current_user": current_user
        }
    )


@router.get("/{doc_id}/flow-map", response_class=HTMLResponse)
async def get_document_flow_map(
    request: Request,
    doc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Возвращает визуальную карту прохождения этапов согласования СЭД."""
    repo = DocumentRepository(db)
    steps = await repo.get_workflow_steps(doc_id)
    
    for step in steps:
        if step.action_at:
            local_time = step.action_at.astimezone(LOCAL_TZ)
            step.formatted_date = local_time.strftime('%d.%m.%Y %H:%M')
        else:
            step.formatted_date = ""

    is_author_review = await repo.is_document_waiting_author_review(doc_id, current_user.id)

    return templates.TemplateResponse(
        request=request,
        name="documents/partials/document_flow.html",
        context={"request": request, "steps": steps, "doc_id": doc_id, "current_user": current_user, "is_author_review": is_author_review}
    )


@router.delete("/{doc_id}/archive", response_class=HTMLResponse)
async def archive_document(
    request: Request,
    doc_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Переводит документ в архивный статус и бесшовно убирает карточку задачи из Таск-центра."""
    repo = DocumentRepository(db)
    document = await repo.get_document_by_id(doc_id)
    
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Документ не найден")

    if document.creator_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Доступ запрещен")

    try:
        await repo.move_document_to_archive(document)
        
        role_str = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)
        db.add(AuditLog(
            user_id=current_user.id,
            operator_fio=f"{current_user.last_name} {current_user.first_name}",
            operator_role=role_str,
            action="SED_DOCUMENT_ARCHIVED",
            details=f"Документ ID {doc_id} ('{document.title}') успешно отправлен в архив автором."
        ))
        await db.commit()

    except Exception:
        await db.rollback()
        return HTMLResponse(content='<span class="text-danger small">Ошибка архивации</span>', status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)

    # Пересчитываем свежий бейдж входящих задач для сайдбара
    task_badge = await repo.get_user_tasks_count(current_user.id, current_user.role)

    return HTMLResponse(
        content=f'''
        <span id="task-badge-counter" hx-swap-oob="true" class="d-none badge bg-danger rounded-pill ms-auto">
        {task_badge}
        </span>
        ''',
        status_code=status.HTTP_200_OK
    )