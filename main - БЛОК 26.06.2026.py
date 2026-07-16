from fastapi import FastAPI, Request, Response
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager

# Импорты инфраструктуры базы данных и моделей
from app.core.database import AsyncSessionLocal  # Проверьте имя вашей фабрики сессий
from app.core.seeds import run_system_seeds  # ИМПОРТИРУЕМ НАШИ СИДЫ

# Импорты всех роутеров
from app.routes.materials import router as materials_router
from app.routes.auth import router as auth_router
from app.routes.admin import router as admin_router
from app.routes.projects import router as projects_router
from app.routes.inventory import router as inventory_router
from app.routes.reports import router as reports_router
from app.routes.dashboard import router as dashboard_dispatcher
from app.routes.dashboard.admin import router as admin_dashboard_router
from app.routes.dashboard.accountant import router as accountant_dashboard_router
from app.routes.dashboard.keeper import router as keeper_dashboard_router
from app.routes.warehouses import router as warehouses_router
from app.routes.documents import router as documents_router 
from app.routes.admin_workflow import router as admin_workflow_router

@asynccontextmanager
async def lifespan(app):
    # Вызываем изолированную функцию сидов при старте приложения
    async with AsyncSessionLocal() as db:
        await run_system_seeds(db)
    print("🚀 Event Loop свободен, сервер готов принимать входящие соединения...")
    yield

app = FastAPI(lifespan=lifespan)

app.mount("/static", StaticFiles(directory="static"), name="static")

# Подключаем роутеры
app.include_router(materials_router)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(projects_router)
app.include_router(inventory_router)
app.include_router(reports_router)
app.include_router(dashboard_dispatcher)
app.include_router(admin_dashboard_router)
app.include_router(accountant_dashboard_router)
app.include_router(keeper_dashboard_router)
app.include_router(warehouses_router)
app.include_router(documents_router)
app.include_router(admin_workflow_router)



@app.get("/")
async def root():
    return RedirectResponse(url="/auth/login")
    
@app.exception_handler(401)
async def auth_exception_handler(request: Request, exc: Exception):
    # return RedirectResponse(url="/auth/login")
    # Если запрос пришел от HTMX
    if request.headers.get("HX-Request"):
        return Response(status_code=401, headers={"HX-Redirect": "/auth/login"})

    return RedirectResponse(url="/auth/login", status_code=303)

from fastapi.exceptions import RequestValidationError
import logging

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """Глобальный перехватчик ошибок 422 для вывода точной причины в консоль uvicorn"""
    print("\n" + "❌" * 30)
    print("КРИТИЧЕСКАЯ ОШИБКА ВАЛИДАЦИИ (422) НА БЭКЕНДЕ:")
    print(f"Адрес запроса: {request.method} {request.url.path}")
    
    # Выводим подробный JSON с указанием на конкретное невалидное поле
    for error in exc.errors():
        print(f"-> Поле: {'.'.join(str(p) for p in error['loc'])} | Причина: {error['msg']} | Переданный тип: {error['type']}")
    
    print("❌" * 30 + "\n")
    
    # Возвращаем стандартный ответ для HTMX, чтобы страница не ломалась
    if request.headers.get("HX-Request"):
        return Response(
            content=f'<div class="alert alert-danger font-monospace py-1 px-3 small m-0">Ошибка 422: неверные параметры формы или сбой авторизации</div>',
            status_code=422
        )
    return JSONResponse(status_code=422, content={"detail": exc.errors()})