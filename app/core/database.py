from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

# 1. Загружаем окружение
load_dotenv()

# 2. Получаем URL
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "").strip()

# 3. Создаем Base (всегда, чтобы импорты в моделях не падали)
Base = declarative_base()

# 4. Инициализируем engine. Если URL пустой, ставим None
if SQLALCHEMY_DATABASE_URL:
    engine = create_engine(SQLALCHEMY_DATABASE_URL)
else:
    engine = None
    print("ВНИМАНИЕ: DATABASE_URL не найден. Проверьте файл .env")

# 5. Настраиваем фабрику сессий. 
# ВАЖНО: Если engine=None, мы не передаем аргумент bind вообще, чтобы избежать TypeError
if engine:
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
else:
    SessionLocal = None

# 6. Функция получения сессии для FastAPI
def get_db():
    if SessionLocal is None:
        raise RuntimeError("Сессия базы данных не инициализирована. Проверьте подключение.")
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()