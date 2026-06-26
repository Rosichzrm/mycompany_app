import os
from datetime import datetime, timezone
from fastapi.templating import Jinja2Templates


from sqlalchemy import select
from app.core.database import AsyncSessionLocal
from app.models.company import SystemSetting
import asyncio

# Определяем путь к папке templates (от корня проекта)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATE_DIR = os.path.join(BASE_DIR, "app", "templates")

# Этот объект мы будем импортировать везде
templates = Jinja2Templates(directory=TEMPLATE_DIR)

# ИСПРАВЛЕНИЕ ДЛЯ PYTHON 3.13:
# Передаем функцию, возвращающую актуальное naive UTC время
templates.env.globals["get_now"] = lambda: datetime.now(timezone.utc).replace(tzinfo=None)


# Функция, которая будет на лету вытаскивать актуальный заголовок из базы для любого шаблона
def get_global_branding():
    try:
        # Так как это синхронный контекст Jinja2, делаем быстрый запрос к БД
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # Запускаем асинхронный метод внутри синхронного
            async def _fetch():
                async with AsyncSessionLocal() as db:
                    res = await db.execute(select(SystemSetting).where(SystemSetting.setting_key == "app_branding"))
                    row = res.scalar_one_or_none()
                    return row.value if row else {"title": "Система Учета ТМЦ"}
            return loop.create_task(_fetch())
    except Exception:
        pass
    return {"title": "Система Учета ТМЦ"}

# Добавляем глобальную функцию в реестр Jinja2
# Теперь в ЛЮБОМ html файле будет доступна переменная {{ global_branding.title }}
templates.env.globals["global_branding"] = get_global_branding()