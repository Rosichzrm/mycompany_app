# app\routes\system\audit.py
from fastapi import APIRouter, Request, Depends, status, Query
from fastapi.responses import HTMLResponse
from sqlalchemy import select, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.templates import templates
from app.core.security import role_required, get_current_user
from app.models import UserRole, AuditLog

router = APIRouter(
    prefix="/admin/audit-logs",
    tags=["admin-audit"],
    dependencies=[Depends(role_required([UserRole.SUPER_ADMIN]))]
)

@router.get("", response_class=HTMLResponse)
async def get_audit_logs(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Просмотр журнала аудита ERP-системы (последние 100 записей)"""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc()).limit(100)
    logs = (await db.scalars(stmt)).all()
    
    return templates.TemplateResponse(
        request=request,
        name="documents/audit_logs_table.html",
        context={
            "request": request,
            "current_user": current_user,
            "logs": logs
        }
    )

@router.get("/search", response_class=HTMLResponse)
async def search_audit_logs(
    request: Request,
    search: str = Query(""),
    db: AsyncSession = Depends(get_db)
):
    """Интерактивный живой поиск HTMX по ФИО, действию или деталям лога"""
    stmt = select(AuditLog)
    
    if search.strip():
        search_filter = f"%{search}%"
        stmt = stmt.where(
            or_(
                AuditLog.operator_fio.ilike(search_filter),
                AuditLog.action.ilike(search_filter),
                AuditLog.details.ilike(search_filter)
            )
        )
        
    stmt = stmt.order_by(AuditLog.created_at.desc()).limit(100)
    logs = (await db.scalars(stmt)).all()
    
    return templates.TemplateResponse(
        request=request,
        name="admin/partials/audit_logs_rows.html",
        context={"request": request, "logs": logs}
    )