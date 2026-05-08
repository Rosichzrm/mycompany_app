import os
from fastapi.templating import Jinja2Templates

# Определяем путь к папке templates (от корня проекта)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEMPLATE_DIR = os.path.join(BASE_DIR, "app", "templates")

# Этот объект мы будем импортировать везде
templates = Jinja2Templates(directory=TEMPLATE_DIR)