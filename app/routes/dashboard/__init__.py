# app\routes\dashboard\__init__.py
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse, HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные чистые импорты из доменных пакетов v2.0
from app.core.database import get_db
from app.core.templates import templates
from app.core.security import get_current_user
from app.models import Employee, UserRole
from app.services import DashboardMetricsService

# Сохраняем префикс родительского роутера для пакета панелей
router = APIRouter(prefix="/dashboard", tags=["Главный диспетчер панелей"])


@router.get("", response_class=RedirectResponse)
async def route_to_role_dashboard(current_user: Employee = Depends(get_current_user)):
    """Главный диспетчер: определяет роль сотрудника и делает редирект на нужный роут."""
    
    if current_user.role == UserRole.SUPER_ADMIN:
        return RedirectResponse(url="/dashboard/admin", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.ACCOUNTANT:
        return RedirectResponse(url="/dashboard/accountant", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.WAREHOUSE_KEEPER:
        return RedirectResponse(url="/dashboard/keeper", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.CLERK:
        return RedirectResponse(url="/dashboard/clerk", status_code=status.HTTP_303_SEE_OTHER)
        
    elif current_user.role == UserRole.SUPPLY_OFFICER:
        return RedirectResponse(url="/materials", status_code=status.HTTP_303_SEE_OTHER)
        
    else:
        return RedirectResponse(url="/pto/tasks", status_code=status.HTTP_303_SEE_OTHER)


# =========================================================================
# ЭНДПОИНТ КОТОРЫЙ АВТОМАТИЧЕСКИ ОБНОВЛЯЕТ СПИСОК ЗАДАЧ (HTMX ПОЛЛИНГ)
# =========================================================================

@router.get("/tasks/refresh", response_class=HTMLResponse)
async def refresh_task_center(
    request: Request, 
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Поллинг Таск-центра: возвращает свежую разметку списка задач в зависимости от роли."""
    metrics_service = DashboardMetricsService(db)
    
    # Сервис изолирует и возвращает только доступные текущему пользователю ордера и ликвидации складов
    if current_user.role in [UserRole.SUPER_ADMIN, UserRole.ACCOUNTANT]:
        tasks = await metrics_service.get_enriched_tasks(status_filter="pending")
    else:
        tasks = await metrics_service.get_enriched_tasks(
            status_filter=["pending", "rejected"], 
            requester_id=current_user.id
        )
        
    return templates.TemplateResponse(
        request=request, 
        name="partials/task_center_list.html",
        context={"request": request, "tasks": tasks, "current_user": current_user}
    )
    
from fastapi.responses import JSONResponse
from app.core.security import role_required
from app.repositories import DashboardRepository

# =========================================================================
# ЭНДПОИНТЫ ДИНАМИЧЕСКОГО КОНСТРУКТОРА ЗОН ДЛЯ АДМИНИСТРАТОРА
# =========================================================================

@router.get("/manage/roles-widgets", response_class=HTMLResponse)
async def get_roles_widgets_matrix(
    request: Request,
    db: AsyncSession = Depends(get_db),
    # СТРОГИЙ ФИКС: Безопасная декларативная проверка прав SUPER_ADMIN через Depends
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Страница координатной матрицы привязки виджетов к ролям системы"""
    repo = DashboardRepository(db)
    widgets = await repo.get_all_widgets_sorted()
    
    return templates.TemplateResponse(
        request=request,
        name="dashboard/manage_roles_widgets.html",
        context={
            "request": request,
            "current_user": user,
            "widgets": widgets,
            "all_roles": [r.value for r in UserRole]
        }
    )


@router.post("/save-widget-permissions")
async def save_widget_permissions(
    request: Request,
    db: AsyncSession = Depends(get_db),
    # СТРОГИЙ ФИКС: Исключаем ручные проверки прав, вынося контроль в слой Depends
    user: Employee = Depends(role_required([UserRole.SUPER_ADMIN]))
):
    """Асинхронное HTMX-сохранение выбранной координатной зоны для конкретного виджета и роли"""
    form_data = await request.form()
    widget_key = form_data.get("widget_key")
    
    # Ищем настраиваемый виджет в СУБД PostgreSQL
    repo = DashboardRepository(db)
    # Защитный кастинг строки в чистый str для линтеров
    widget = await repo.get_widget_by_key(str(widget_key))
    
    if not widget:
        return HTMLResponse(
            content='<span class="text-danger small">Ошибка: виджет не найден</span>', 
            status_code=status.HTTP_404_NOT_FOUND
        )
        
    # Пересобираем карту размещения по зонам на основе выпадающих списков Select
    new_placement = {}
    for key, value in form_data.items():
        if key.startswith("placement_") and value != "none":
            # Вырезаем префикс "placement_", чтобы получить чистый ключ роли
            role_name = key.replace("placement_", "")
            new_placement[role_name] = str(value)
            
    # Записываем обновленный JSON-маппинг в базу данных
    await repo.update_widget_placement(widget, new_placement)
    await db.commit()  # Закрываем транзакцию Unit of Work в контроллере
    
    print(f" ⚙️ [ПАНЕЛЬ ERP] Для виджета {widget_key} успешно сохранены зоны: {new_placement}")
    
    # Возвращаем легкий изолированный бейдж с анимацией подтверждения
    return HTMLResponse(content='<span class="save-badge"> Расположение ✓ сохранено</span>')