from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Response, status
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles

# Централизованные чистые импорты из доменной архитектуры v2.0
from app.core.database import AsyncSessionLocal
from app.core.seeds import run_system_seeds
from app.core.templates import BRANDING_CACHE
from app.models import SystemSetting

# СТРОГИЙ ФИКС ИМПОРТОВ: Вместо 14 старых путей забираем один агрегированный api_router,
# собранный нами на основе доменных пакетов по правилам чистой архитектуры DDD
from app.routes import api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    ЕДИНЫЙ ЦЕНТР ЖИЗНЕННОГО ЦИКЛА FastAPI (lifespan).
    Безопасно инициализирует системные данные и кэш при старте, освобождая Event Loop.
    """
    print("🚀 [ИНИЦИАЛИЗАЦИЯ ERP] Запуск предстартовых проверок инфраструктуры...")
    
    async with AsyncSessionLocal() as db:
        # 1. Запуск автоматического наполнения системных настроек и виджетов через репозитории
        try:
            await run_system_seeds(db)
        except Exception as e:
            print(f"⚠️  Ошибка применения системных сидов: {e}")

        # 2. Инициализация глобального In-Memory кэша брендинга при старте сервера
        # Полностью исключает Deadlocks в потоках синхронного рендеринга шаблонов Jinja2
        try:
            # Импортируем репозиторий настроек, который мы создали для сидов
            from app.repositories.system.settings import SystemSettingRepository
            setting_repo = SystemSettingRepository(db)
            
            # Извлекаем настройку через кэширующий метод v2.0
            row = await setting_repo.get_by_key("app_branding")
            if row and row.value:
                BRANDING_CACHE.update(row.value)
                print(f"🎨 Динамический брендинг успешно загружен в память сервера: {BRANDING_CACHE}")
        except Exception as e:
            print(f"⚠️  Предупреждение: Не удалось загрузить динамический брендинг из БД: {e}")

    print("🚀 Event Loop свободен, асинхронный сервер готов принимать входящие HTMX-соединения...")
    yield
    print("🛑 Сервер ERP успешно остановлен, пул асинхронных соединений закрыт.")


# Инициализация приложения с привязкой к единому lifespan-менеджеру
app = FastAPI(
    title="Система Учета ТМЦ и СЭД",
    lifespan=lifespan
)

# Монтируем статические файлы (стили, скрипты HTMX)
app.mount("/static", StaticFiles(directory="static"), name="static")

# Подключаем единый агрегированный роутер веб-эндпоинтов
app.include_router(api_router)


@app.get("/")
async def root():
    """Точка входа: автоматическая переадресация на экран авторизации"""
    return RedirectResponse(url="/auth/login")
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

# =========================================================================
# ГЛОБАЛЬНЫЕ ПЕРЕХВАТЧИКИ ИСКЛЮЧЕНИЙ И ОШИБКИ АВТОРИЗАЦИИ (401)
# =========================================================================

@app.exception_handler(401)
async def auth_exception_handler(request: Request, exc: Exception):
    """
    Глобальный обработчик неавторизованных сессий.
    Умный редирект: для HTMX отдает HX-Redirect, для браузера — 303 статус.
    """
    # Если запрос пришел от асинхронного HTMX-компонента
    if request.headers.get("HX-Request"):
        return Response(
            status_code=status.HTTP_401_UNAUTHORIZED, 
            headers={"HX-Redirect": "/auth/login"}
        )
    
    # Стандартный редирект браузера через метод SEE_OTHER
    return RedirectResponse(url="/auth/login", status_code=status.HTTP_303_SEE_OTHER)


# =========================================================================
# ПЕРЕХВАТЧИК ОШИБОК ВАЛИДАЦИИ ФОРМ (422) ДЛЯ HTMX И UVICORN LOGS
# =========================================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """
    Глобальный перехватчик ошибок 422.
    Детально парсит невалидные Pydantic-поля, выводит лог в консоль Uvicorn 
    и возвращает безопасный фрагмент для HTMX-интерфейса без падения фронтенда.
    """
    print("\n" + "❌" * 30)
    print("🚨 КРИТИЧЕСКАЯ ОШИБКА ВАЛИДАЦИИ СХЕМ (422) НА БЭКЕНДЕ:")
    print(f"📍 Адрес запроса: {request.method} {request.url.path}")
    
    # Выводим подробный JSON с указанием на конкретное невалидное поле Pydantic v2
    for error in exc.errors():
        field_path = ".".join(str(p) for p in error["loc"])
        print(
            f"  -> Поле: [{field_path}] "
            f"| Причина: {error['msg']} "
            f"| Переданный тип: {error['type']}"
        )
        
    print("❌" * 30 + "\n")
    
    # Возвращаем изолированную разметку ошибки для вставки на страницу через HTMX
    if request.headers.get("HX-Request"):
        return Response(
            content=(
                '<div class="alert alert-danger font-monospace py-1 px-3 small m-0">'
                '⚠️  Ошибка 422: неверные параметры формы или сбой валидации данных.'
                '</div>'
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        
    # Для API-клиентов и автотестов pytest отдаем стандартный JSON-ответ
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, 
        content={"detail": exc.errors()}
    )