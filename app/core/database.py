import os
from dotenv import load_dotenv
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

# 1. Загружаем окружение
load_dotenv()

# 2. Получаем URL
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# 3. Создаем Base (всегда, чтобы импорты в моделях не падали)
Base = declarative_base()

import app.models.dashboard

# Асинхронный движок
if SQLALCHEMY_DATABASE_URL:
    engine = create_async_engine(SQLALCHEMY_DATABASE_URL, echo=True)
else:
    engine = None
    print("ВНИМАНИЕ: DATABASE_URL не найден.")

# Фабрика асинхронных сессий
if engine:
    AsyncSessionLocal = async_sessionmaker(
        bind=engine, 
        class_=AsyncSession, 
        expire_on_commit=False
    )
else:
    AsyncSessionLocal = None

# Асинхронный генератор для FastAPI
async def get_db():
    if AsyncSessionLocal is None:
        raise RuntimeError("Сессия БД не инициализирована.")
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()