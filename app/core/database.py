# app\core\database.py
import os
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

# 1. Загружаем переменные окружения из .env файла
load_dotenv()

# 2. Считываем URL подключения к PostgreSQL
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "").strip()


# 3. ЭТАЛОН СИНТАКСИСА SQLAlchemy 2.0: Объявление современной декларативной базы
class Base(DeclarativeBase):
    """
    Новый базовый класс метаданных для SQLAlchemy 2.0.
    Автоматически поддерживает строгую аннотацию типов Mapped[] и сборку схем.
    """
    pass


# Инициализация асинхронного движка с оптимизацией пула под PostgreSQL
if SQLALCHEMY_DATABASE_URL:
    engine = create_async_engine(
        SQLALCHEMY_DATABASE_URL, 
        echo=False,  # Выставляем False для продакшена, чтобы логи не забивали диск сырыми SQL-запросами
        pool_size=10,  # Базовое количество постоянных соединений в пуле
        max_overflow=20,  # Максимальное количество дополнительных временных соединений
        pool_recycle=1800,  # Сброс соединений каждые 30 минут для защиты от обрывов со стороны СУБД
        pool_pre_ping=True  # Проверка живое ли соединение перед выдачей его в роутер FastAPI
    )
else:
    engine = None
    print("⚠️  КРИТИЧЕСКОЕ ВНИМАНИЕ: Переменная DATABASE_URL не найдена в окружении .env")


# Фабрика асинхронных сессий (стандарт SQLAlchemy 2.0)
if engine:
    AsyncSessionLocal = async_sessionmaker(
        bind=engine, 
        class_=AsyncSession, 
        expire_on_commit=False  # Защищает от стирания данных из объектов ORM после commit()
    )
else:
    AsyncSessionLocal = None


# Асинхронный генератор сессий для внедрения зависимостей (FastAPI Depends)
async def get_db():
    """
    Контекстный менеджер жизненного цикла сессии.
    Идеально изолирует транзакцию в рамках одного HTTP-запроса.
    """
    if AsyncSessionLocal is None:
        raise RuntimeError("Критическая ошибка: Фабрика сессий БД не инициализирована.")
    
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()  # Атомарно откатываем транзакцию при любой ошибке бизнес-логики в сервисе/роутере
            raise
        finally:
            await session.close()  # Гарантированно возвращаем соединение в пул


# СТРОГИЙ ФИКС: Ленивый импорт всего пакета моделей.
# Гарантирует, что к моменту инициализации этого файла Alembic и SQLAlchemy 
# увидят абсолютно ВСЕ доменные таблицы через Base.metadata
import app.models  # noqa: F401