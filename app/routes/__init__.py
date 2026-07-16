# app/routes/__init__.py
from fastapi import APIRouter

# Импортируем укрупненные доменные роутеры из подпапок
from app.routes.auth_hr import auth_hr_router
from app.routes.chat import chat_router
from app.routes.storage import storage_router
from app.routes.document_flow import document_flow_router
from app.routes.system import system_router

# Импортируем подсистему дашбордов (включая __init__.py и файлы ролей)
from app.routes.dashboard.__init__ import router as dashboard_main_router
from app.routes.dashboard.admin import router as dashboard_admin_router
from app.routes.dashboard.accountant import router as dashboard_accountant_router
from app.routes.dashboard.keeper import router as dashboard_keeper_router

api_router = APIRouter()

# Подключаем модули верхнего уровня
api_router.include_router(auth_hr_router)
api_router.include_router(chat_router)
api_router.include_router(storage_router)
api_router.include_router(document_flow_router)
api_router.include_router(system_router)

# Подключаем подсистему ролевых дашбордов
api_router.include_router(dashboard_main_router)
api_router.include_router(dashboard_admin_router)
api_router.include_router(dashboard_accountant_router)
api_router.include_router(dashboard_keeper_router)