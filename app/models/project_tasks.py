from sqlalchemy import Column, String, ForeignKey, Date, Text, Float, Enum, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimestampMixin
from app.core.database import Base
import enum

class TaskStatus(enum.Enum):
    TODO = "К выполнению"
    IN_PROGRESS = "В работе"
    REVIEW = "На проверке"
    DONE = "Готово"
    CANCELED = "Отменено"
    
class TaskPriority(enum.Enum):
    LOW = "Низкий"
    MEDIUM = "Средний"
    HIGH = "Высокий"
    URGENT = "Критический"
    
# 1. ТИПЫ ДЕЯТЕЛЬНОСТИ ПРЕДПРИЯТИЯ
class ProjectType(enum.Enum):
    CONSTRUCTION = "Строительный подряд"
    GENERAL_BUSINESS = "Общехозяйственная деятельность"
    SAFETY = "Охрана труда и ТБ"
    
# 2. КАТЕГОРИИ ДОКУМЕНТОВ ДЛЯ ВКЛАДОК
class FileCategory(enum.Enum):
    OVERVIEW = "overview"       # Общие файлы объекта
    CONTRACT = "contract"       # Договорные документы
    SUPPLY = "supply"           # Снабжение/Спецификации
    REGULATIONS = "regulations" # Нормативные акты
    ID = "id"                   # Исполнительная документация
    EXECUTION = "execution"     # Выполнение/Акты КС-2
    SAFETY = "safety"           # Техника безопасности и охрана труда    

class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    project_type: Mapped[ProjectType] = mapped_column(Enum(ProjectType), default=ProjectType.CONSTRUCTION)
    address: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    
    # Договор подряда (заполняется опционально в зависимости от ProjectType)
    contract_number: Mapped[str | None] = mapped_column(String(100))
    contract_date: Mapped[Date | None] = mapped_column(Date)
    contract_price: Mapped[float | None] = mapped_column(Float)
    
    start_date: Mapped[Date | None] = mapped_column(Date)
    deadline: Mapped[Date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String, default="active")

    tasks: Mapped[list["Task"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    files: Mapped[list["ProjectFile"]] = relationship(back_populates="project", cascade="all, delete-orphan")

# НОВАЯ МОДЕЛЬ ДЛЯ ФАЙЛОВ ОБЪЕКТА
class ProjectFile(Base, TimestampMixin):
    __tablename__ = "project_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int | None] = mapped_column(Integer)
    # Привязка файла к конкретной вкладке (категории)
    category: Mapped[FileCategory] = mapped_column(Enum(FileCategory), default=FileCategory.OVERVIEW)

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    project: Mapped["Project"] = relationship(back_populates="files")

class Task(Base, TimestampMixin):
    __tablename__ = "tasks"
    
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    
    status: Mapped[TaskStatus] = mapped_column(Enum(TaskStatus), default=TaskStatus.TODO)
    priority: Mapped[TaskPriority] = mapped_column(Enum(TaskPriority), default=TaskPriority.MEDIUM)
    
    deadline: Mapped[Date | None] = mapped_column(Date)
    estimated_hours: Mapped[float | None] = mapped_column(Float) # План часов

    # Внешние ключи
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    creator_id: Mapped[int] = mapped_column(ForeignKey("employees.id")) # Кто поставил
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id")) # Кто делает

    # Связи
    project: Mapped["Project"] = relationship(back_populates="tasks")
    creator: Mapped["Employee"] = relationship(foreign_keys=[creator_id])
    assignee: Mapped["Employee"] = relationship(foreign_keys=[assignee_id])