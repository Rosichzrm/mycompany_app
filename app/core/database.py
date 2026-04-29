from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
import os
from dotenv import load_dotenv

load_dotenv()

# Берем URL из .env (например: postgresql://user:pass@localhost/dbname)
# SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL")

SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "").replace("\xa0", " ").strip()

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

# Класс для управления сессией (Dependency Injection)
class DatabaseContext:
    def __init__(self):
        self.db = SessionLocal()

    def __enter__(self):
        return self.db

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.db.close()

# Функция для FastAPI Dependency Injection
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()