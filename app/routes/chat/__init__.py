# app\routes\chat\__init__.py
from fastapi import APIRouter
from .messenger import router as messenger_router

# Создаем единый доменный роутер для модуля кадрового учета
chat_router = APIRouter()

chat_router.include_router(messenger_router)