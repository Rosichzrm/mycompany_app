import os
from datetime import datetime, timezone
from fastapi.templating import Jinja2Templates

# Определяем путь к папке templates (от корня проекта)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATE_DIR = os.path.join(BASE_DIR, "app", "templates")

# Этот объект мы будем импортировать везде
templates = Jinja2Templates(directory=TEMPLATE_DIR)

# ИСПРАВЛЕНИЕ ДЛЯ PYTHON 3.13:
# Передаем функцию, возвращающую актуальное naive UTC время
templates.env.globals["get_now"] = lambda: datetime.now(timezone.utc).replace(tzinfo=None)