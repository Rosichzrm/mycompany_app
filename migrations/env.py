import sys
import asyncio
import os
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.ext.asyncio import create_async_engine
from alembic import context

# 1. ФИКС: Импортируем DeclarativeBase из вашей структуры моделей
from app.core.database import Base

# 2. КРИТИЧЕСКИЙ ФИКС: Принудительно импортируем абсолютно ВСЕ файлы моделей,
# чтобы они зарегистрировались в метаданных DeclarativeBase.metadata перед автогенерацией!
from app.models import audit
from app.models import company
from app.models import inventory
from app.models import leaveRequest_timeSheet
from app.models import warehouse
from app.models import project_tasks
from app.models import dashboard

os.environ['PGCLIENTENCODING'] = 'utf8'

# Получаем объект конфигурации Alembic
config = context.config

# Настройка логирования
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Фиксируем единые метаданные для сверки схемы СУБД
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Запуск миграций в offline-режиме (генерация SQL-скриптов)."""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    """Вспомогательная синхронная функция для исполнения миграций внутри асинхронного контекста."""
    context.configure(connection=connection, target_metadata=target_metadata)

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Запуск миграций в online-режиме (для асинхронного драйвера asyncpg)."""
    
    # Считываем асинхронный URL из alembic.ini или переменных окружения (.env)
    db_url = config.get_main_option("sqlalchemy.url")
    
    # Создаем правильный асинхронный движок
    connectable = create_async_engine(
        db_url,
        poolclass=pool.NullPool,
        connect_args={"options": "-c client_encoding=utf8"}  # ФИКС под синтаксис psycopg
    )

    async with connectable.connect() as connection:
        # run_sync выполняет синхронную функцию do_run_migrations в асинхронном потоке соединения
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()

if context.is_offline_mode():
    run_migrations_offline()
else:
    # ФИКС ДЛЯ WINDOWS И Psycopg: Принудительно настраиваем SelectorEventLoop
    if sys.platform == "win32":
        import selectors
        loop = asyncio.SelectorEventLoop(selectors.SelectSelector())
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(run_migrations_online())
        finally:
            loop.close()
    else:
        # Для Linux / macOS оставляем стандартный запуск
        asyncio.run(run_migrations_online())