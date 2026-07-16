# app/core/templates.py
import os
from pathlib import Path
from datetime import datetime, timezone
from fastapi import Request
from fastapi.templating import Jinja2Templates

# 1. ПЕРЕХОД НА PATHLIB: Безопасное и объектное определение директорий (защита от багов путей на Linux/Windows)
BASE_DIR = Path(__file__).resolve().parent.parent.parent
TEMPLATE_DIR = BASE_DIR / "app" / "templates"

# Инициализация Jinja2
templates = Jinja2Templates(directory=str(TEMPLATE_DIR))


# 2. СТРОГИЙ ФИКС ДЛЯ PYTHON 3.13+ И TIMESTAMPTZ: 
# Удален .replace(tzinfo=None). Теперь функция генерирует полноценный timezone-aware объект UTC,
# что исключает падение шаблонов при сравнении дат со строгими полями СУБД PostgreSQL.
templates.env.globals["get_now"] = lambda: datetime.now(timezone.utc)


# 3. ГЛОБАЛЬНЫЙ КЭШ: Хранит настройки брендинга в оперативной памяти сервера (In-Memory)
BRANDING_CACHE = {"title": "Система Учета ТМЦ", "theme": "default"}


def fetch_global_branding_sync() -> dict[str, str]:
    """
    Мгновенно отдает брендинг из памяти без обращений к СУБД.
    Полностью защищает движок рендеринга Jinja2 от взаимоблокировок процессов (Deadlocks).
    """
    return BRANDING_CACHE

    
# Регистрация глобальной функции в контексте Jinja2
templates.env.globals["global_branding"] = fetch_global_branding_sync


def inject_global_task_badge(request: Request) -> dict[str, int]:
    """
    Контекстный процессор FastAPI.
    Автоматически прокидывает бэйдж задач (Task Badge) во ВСЕ шаблоны Jinja2.
    """
    # Если в объекте request нет task_badge (например, на странице логина или ошибок), выводим 0
    return {"task_badge": getattr(request.state, "task_badge", 0)}


# Регистрируем процессор контекста
templates.context_processors.append(inject_global_task_badge)