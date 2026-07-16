# app/core/seeds.py
import sys
import asyncio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import Employee, UserRole, SystemSetting, DashboardWidget  

# Импортируем готовые репозитории из нашего центрального пакета
from app.repositories import UserRepository, DashboardRepository, SystemSettingRepository

async def run_system_seeds(db: AsyncSession) -> None:
    print("🌱 Запуск инициализации системных настроек и модулей через репозитории...")
    
    # Инициализируем репозитории, передавая им текущую сессию
    user_repo = UserRepository(db)
    dashboard_repo = DashboardRepository(db)
    setting_repo = SystemSettingRepository(db)

    # 1. СИД СУПЕР-АДМИНИСТРАТОРА
    # Используем метод репозитория для проверки количества админов
    if await user_repo.count_super_admins() == 0:
        first_admin_data = {
            "username": "admin",
            "first_name": "Главный",
            "last_name": "Администратор",
            "email": "admin@company.com",
            "role": UserRole.SUPER_ADMIN,
            "position": "Начальник отдела ИТ",
            "hashed_password": hash_password("admin123")
        }
        await user_repo.create_employee(first_admin_data)
        print("🔑 Создан первоначальный Супер-администратор: логин 'admin', пароль 'admin123'")

    # 2. СИДЫ СИСТЕМНЫХ ВИДЖЕТОВ
    required_widgets = {
        "monthly_report_block": "Блок ежемесячного отчета ТМЦ",
        "inventory_lifecycle_block": "Управление инвентаризационными ведомостями",
        "inventory_commission_block": "Издание и реестр приказов инвентаризации",  
        "my_commission_block": "Блок мои комиссии",
        "material_requests_block": "Блок оперативных заявок на ТМЦ"        
    }
    
    default_placements = {
        "monthly_report_block": {"SUPER_ADMIN": "zone-analytics", "ACCOUNTANT": "zone-analytics"},
        "inventory_lifecycle_block": {"SUPER_ADMIN": "zone-operations", "WAREHOUSE_KEEPER": "zone-operations"},
        "inventory_commission_block": {"SUPER_ADMIN": "zone-forms", "CLERK": "zone-forms", "CHIEF_ENGINEER": "zone-forms"},
        "my_commission_block": {"SUPER_ADMIN": "zone-forms", "CLERK": "zone-forms"},
        "material_requests_block": {"SUPER_ADMIN": "zone-forms", "WAREHOUSE_KEEPER": "zone-forms"}
    }
    
    for key, title in required_widgets.items():
        # Используем метод репозитория, который мы настраивали для дашборда
        if not await dashboard_repo.get_widget_by_key(key):
            new_widget = DashboardWidget(
                widget_key=key,
                title=title,
                placement=default_placements.get(key, {})
            )
            db.add(new_widget)
            print(f"📦 Инициализирован виджет: [{key}]")

    # 3. СИД ГЛОБАЛЬНЫХ НАСТРОЕК СИСТЕМЫ
    required_settings = {
        "app_branding": {"title": "Система Учета ТМЦ", "theme": "default"},
        "company_info": {"name": "ООО Предприятие", "inn": "", "kpp": ""},
        "file_storage": {"max_file_size_mb": 50, "allowed_extensions": [".pdf", ".xlsx", ".png", ".jpg"]},
        "processes_tasks": {"auto_archive_days": 30, "require_manager_approval": True}
    }
    
    for key, default_val in required_settings.items():
        # Используем новый созданный метод репозитория настроек
        if not await setting_repo.get_by_key(key):
            await setting_repo.create({"setting_key": key, "value": default_val})
            print(f"⚙️ Создана системная настройка: [{key}]")

    # Сохраняем все изменения одной атомарной транзакцией
    await db.commit()
    print("✨ Все сиды успешно применены!")


if __name__ == "__main__":
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        
    async def main_direct_run():
        if AsyncSessionLocal is None:
            print("❌ Ошибка: Движок БД не инициализирован.")
            return
        async with AsyncSessionLocal() as session:
            await run_system_seeds(session)
            
    asyncio.run(main_direct_run())