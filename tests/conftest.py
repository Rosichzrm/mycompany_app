import sys
import asyncio
import selectors
import pytest
import pytest_asyncio
from collections.abc import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from main import app  
from app.core.database import get_db, Base  

TEST_DATABASE_URL = "postgresql+psycopg://postgres:123@192.168.0.127:5432/test_my_app_db"

test_engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestingSessionLocal = async_sessionmaker(bind=test_engine, class_=AsyncSession, expire_on_commit=False)


def pytest_asyncio_loop_factories():
    """Фикс цикла событий для Windows."""
    if sys.platform == "win32":
        return {"selector": lambda: asyncio.SelectorEventLoop(selectors.SelectSelector())}
    return {}


@pytest_asyncio.fixture(autouse=True)
async def prepare_database():
    """
    Безопасная подготовка таблиц. Использует метаданные напрямую 
    из импортированного app приложения FastAPI.
    """
    import app.core.database as db_module
    db_module.engine = test_engine
    db_module.AsyncSessionLocal = TestingSessionLocal

    async with test_engine.begin() as conn:
        # Сбрасываем и создаем только те таблицы, которые реально импортированы в приложении
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    
    yield
    
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Чистая изолированная сессия для теста."""
    async with TestingSessionLocal() as session:
        yield session


@pytest_asyncio.fixture
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """Клиент с подменой get_db."""
    async def _get_db_override() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db] = _get_db_override
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
        
    app.dependency_overrides.clear()