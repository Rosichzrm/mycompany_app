# app/routes/system/config.py
from fastapi import APIRouter, Request, Depends, HTTPException, status, Form
from fastapi.responses import HTMLResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core import security
from app.core.security import role_required
from app.models import UserRole, Employee
from app.repositories import SystemSettingRepository

router = APIRouter(
    prefix="/admin/config",
    tags=["System Configuration"],
    # Жесткая инженерная RBAC-защита: доступ только для суперадминистратора
    dependencies=[Depends(role_required([UserRole.SUPER_ADMIN]))]
)

@router.post("/change-employee-password/{employee_id}")
async def change_employee_password(
    employee_id: int,
    new_password: str = Form(...),
    db: AsyncSession = Depends(get_db)
):
    """Принудительный сброс пароля сотрудника суперадминистратором (Админ-контур)"""
    
    # 1. Извлекаем целевую учетную запись из СУБД PostgreSQL
    result = await db.execute(
        f"SELECT * FROM employees WHERE id = :id", {"id": employee_id}
    )
    employee = result.scalars().first()
    
    if not employee:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Целевой сотрудник не найден в кадровой базе данных"
        )
        
    # 2. Генерируем новый хэш безопасности и обновляем реквизиты
    employee.hashed_password = security.hash_password(new_password)
    
    # Сохраняем plain-текст для отображения администратору в реестре (до первой смены)
    if hasattr(employee, "plain_password"):
        employee.plain_password = new_password
        
    await db.commit()
    return {
        "status": "success", 
        "message": f"Пароль пользователя @{employee.username} успешно изменен суперадминистратором"
    }

@router.post("/update-system-config/{config_key}", response_class=HTMLResponse)
async def update_config(
    config_key: str,
    request: Request,
    db: AsyncSession = Depends(get_db)
):
    """Обновление системных конфигураций JSON из HTMX-форм с автоматической очисткой кэша ядра"""
    form_data = await request.form()
    setting_repo = SystemSettingRepository(db)
    
    # Извлечение настройки инкапсулировано внутри репозитория v2.0
    setting = await setting_repo.get_by_key(config_key)
    if not setting:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail=f"Системная конфигурация '{config_key}' не найдена в базе данных"
        )
    
    # Сбор и валидация параметров из входящего HTMX-пакета
    new_payload = {}
    if config_key == "app_branding":
        new_payload = {
            "title": form_data.get("title", "Система Учета ТМЦ").strip(),
            "theme": form_data.get("theme", "default").strip()
        }
    elif config_key == "company_info":
        new_payload = {
            "name": form_data.get("name", "").strip(),
            "inn": form_data.get("inn", "").strip(),
            "kpp": form_data.get("kpp", "").strip()
        }
    elif config_key == "file_storage":
        new_payload = {
            "max_file_size_mb": int(form_data.get("max_file_size_mb", 50)),
            "allowed_extensions": form_data.getlist("allowed_extensions")
        }
    elif config_key == "processes_tasks":
        new_payload = {
            "auto_archive_days": int(form_data.get("auto_archive_days", 30)),
            "require_manager_approval": form_data.get("require_manager_approval") == "true"
        }
    
    # ДЕЛЕГИРОВАНИЕ СОХРАНЕНИЯ: Репозиторий сам выставляет flag_modified и делает db.commit()
    # (Добавьте метод update_value в ваш репозиторий для инкапсуляции транзакций)
    if hasattr(setting_repo, "update_value"):
        await setting_repo.update_value(setting, new_payload)
    else:
        from sqlalchemy.orm.attributes import flag_modified
        setting.value = new_payload
        flag_modified(setting, "value")
        await db.commit()
    
    # ФИКС КЭША & ИМПОРТА: Синхронизируем глобальный in-memory кэш брендинга
    if config_key == "app_branding":
        from app.core.security import BRANDING_CACHE
        BRANDING_CACHE.clear()
        BRANDING_CACHE.update(new_payload)
    
    return HTMLResponse(
        content='<div class="alert alert-success p-2 small m-0 shadow-2xs animate-fade-in">'
                '<i class="bi bi-check-circle-fill me-1"></i> Конфигурации успешно применены!'
                '</div>'
    )