from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse
# from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from app.routes.materials import router as materials_router
from app.routes.auth import router as auth_router
from app.routes.admin import router as admin_router
from app.core.security import get_current_user, role_required
from app.routes.projects import router as projects_router

from datetime import datetime
from sqlalchemy import update

# Импортируем напрямую из файлов модулей
# from app.routes.materials import router as materials_router
# from app.routes.warehouses import router as warehouses_router # если есть
# from app.routes.auth import router as auth_router

app = FastAPI()

app.mount("/static", StaticFiles(directory="static"), name="static")
# templates = Jinja2Templates(directory="app/templates")

# Подключаем роутеры
app.include_router(materials_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(projects_router)

@app.get("/")
async def root():
    return RedirectResponse(url="/auth/login")
    
@app.exception_handler(401)
async def auth_exception_handler(request: Request, exc: Exception):
    # return RedirectResponse(url="/auth/login")
    # Если запрос пришел от HTMX
    if request.headers.get("HX-Request"):
        return Response(headers={"HX-Redirect": "/auth/login"})
    
    # Если это обычный переход по ссылке
    return RedirectResponse(url="/auth/login")
    
@app.middleware("http")
async def update_last_seen(request: Request, call_next):
    # Пытаемся получить пользователя из текущей сессии
    # (Это упрощенный пример, логика зависит от того, как вытаскивается user)
    response = await call_next(request)
    
    # Если пользователь авторизован (проверяем наличие куки или зависимость)
    # Здесь можно добавить логику обновления last_seen в БД
    return response