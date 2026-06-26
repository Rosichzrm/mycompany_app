import sys
import asyncio
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.models.company import Employee, UserRole, SystemSetting
from app.models.dashboard import DashboardWidget  
from app.core.security import hash_password

async def run_system_seeds(db: AsyncSession):
    print("🌱 Запуск инициализации системных настроек и модулей...")
    
    # 1. СИД СУПЕР-АДМИНИСТРАТОРА
    admin_stmt = select(Employee).where(Employee.role == UserRole.SUPER_ADMIN)
    admin_res = await db.execute(admin_stmt)
    if not admin_res.scalar_one_or_none():
        first_admin = Employee(
            username="admin",
            first_name="Главный",
            last_name="Администратор",
            role=UserRole.SUPER_ADMIN,
            position="Начальник отдела ИТ",
            hashed_password=hash_password("admin123")
        )
        db.add(first_admin)
        print("🔑 Создан первоначальный Супер-администратор: логин 'admin', пароль 'admin123'")

    # 2. СИДЫ СИСТЕМНЫХ ВИДЖЕТОВ (Добавили 3-й виджет для Приказов)
    required_widgets = {
        "monthly_report_block": "Блок ежемесячного отчета ТМЦ",
        "inventory_lifecycle_block": "Управление инвентаризационными ведомостями",
        "inventory_commission_block": "Издание и реестр приказов инвентаризации",  
        "my_commission_block": "Блок мои комиссии",
        "material_requests_block": "Блок оперативных заявок на ТМЦ"        
    }
    
    # Начальное распределение по умолчанию
    default_placements = {
        "monthly_report_block": {"SUPER_ADMIN": "zone-analytics", "ACCOUNTANT": "zone-analytics"},
        "inventory_lifecycle_block": {"SUPER_ADMIN": "zone-operations", "WAREHOUSE_KEEPER": "zone-operations"},
        "inventory_commission_block": {"SUPER_ADMIN": "zone-forms", "CLERK": "zone-forms"},
        "my_commission_block": {"SUPER_ADMIN": "zone-forms","CLERK": "zone-forms"},
        "material_requests_block": {"SUPER_ADMIN": "zone-forms", "WAREHOUSE_KEEPER": "zone-forms"}
    }
    
    for key, title in required_widgets.items():
        widget_stmt = select(DashboardWidget).where(DashboardWidget.widget_key == key)
        widget_res = await db.execute(widget_stmt)
        if not widget_res.scalar_one_or_none():
            # Назначаем базовые роли, у кого виджет будет включен по умолчанию
            default_roles = [UserRole.SUPER_ADMIN.value]
            if key == "inventory_lifecycle_block":
                default_roles.append(UserRole.WAREHOUSE_KEEPER.value)
            elif key == "inventory_commission_block":
                default_roles.extend(["CLERK", "CHIEF_ENGINEER"]) # Делопроизводитель и Главный инженер
                
            db.add(DashboardWidget(
                widget_key=key,
                title=title,
                allowed_roles=default_roles,
                placement=default_placements.get(key, {})
            ))
            print(f"📦 Инициализирован виджет: [{key}]")

    # 3. СИД ГЛОБАЛЬНЫХ НАСТРОЕК СИСТЕМЫ
    required_settings = {
        "app_branding": {"title": "Система Учета ТМЦ", "theme": "default"},
        "company_info": {"name": "ООО Предприятие", "inn": "", "kpp": ""},
        "file_storage": {"max_file_size_mb": 50, "allowed_extensions": [".pdf", ".xlsx", ".png", ".jpg"]},
        "processes_tasks": {"auto_archive_days": 30, "require_manager_approval": True}
    }
    
    for key, default_val in required_settings.items():
        set_stmt = select(SystemSetting).where(SystemSetting.setting_key == key)
        set_res = await db.execute(set_stmt)
        if not set_res.scalar_one_or_none():
            db.add(SystemSetting(setting_key=key, value=default_val))
            print(f"⚙️ Создана системная настройка: [{key}]")

    await db.commit()
    print("✨ Все сиды успешно применены!")

# Безопасный вызов напрямую: python -m app.core.seeds
if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        
    async def main_direct_run():
        async with AsyncSessionLocal() as session:
            await run_system_seeds(session)
            
    asyncio.run(main_direct_run())