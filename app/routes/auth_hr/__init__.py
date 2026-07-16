# app\routes\auth_hr\__init__.py
from fastapi import APIRouter
from .auth import router as auth_router
from .employees import router as employees_router
from .departments import router as departments_router

# Создаем единый доменный роутер для модуля кадрового учета
auth_hr_router = APIRouter()

auth_hr_router.include_router(auth_router)
auth_hr_router.include_router(employees_router)
auth_hr_router.include_router(departments_router)