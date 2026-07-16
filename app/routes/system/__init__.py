# app\routes\system\__init__.py
from fastapi import APIRouter
from .config import router as config_router
from .audit import router as audit_router
from .projects import router as projects_router
from .tasks import router as tasks_router
from .reports import router as reports_router

system_router = APIRouter()

system_router.include_router(config_router)
system_router.include_router(audit_router)
system_router.include_router(projects_router)
system_router.include_router(tasks_router)
system_router.include_router(reports_router)