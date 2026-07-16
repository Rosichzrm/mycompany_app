# app/models/system/project_tasks.py
from datetime import date
import enum
from typing import Optional
import sqlalchemy as sa
from sqlalchemy import String, ForeignKey, Text, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import TimestampMixin
from app.core.database import Base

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


class Project(TimestampMixin, Base):
    __tablename__ = "projects"

    # id, created_at, updated_at автоматически придут из TimestampMixin.
    # Дублирующую строку id = mapped_column(primary_key=True) убираем.

    name: Mapped[str] = mapped_column(String(200))
    
    # В Postgres создадутся нативные ENUM типы. native_enum=True — стандартное поведение
    project_type: Mapped[ProjectType] = mapped_column(
        sa.Enum(ProjectType, name="projecttype"), 
        default=ProjectType.CONSTRUCTION
    )
    address: Mapped[Optional[str]] = mapped_column(String(500))
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    # Договор подряда (Optional[...] автоматически делает поля NULLABLE в БД)
    contract_number: Mapped[Optional[str]] = mapped_column(String(100))
    contract_date: Mapped[Optional[date]] = mapped_column(sa.Date)
    contract_price: Mapped[Optional[float]] = mapped_column(Float)
    
    start_date: Mapped[Optional[date]] = mapped_column(sa.Date)
    deadline: Mapped[Optional[date]] = mapped_column(sa.Date)
    status: Mapped[str] = mapped_column(String, default="active")

    # Двунаправленные связи со строгой типизацией
    tasks: Mapped[list["Task"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    files: Mapped[list["ProjectFile"]] = relationship(back_populates="project", cascade="all, delete-orphan")


# НОВАЯ МОДЕЛЬ ДЛЯ ФАЙЛОВ ОБЪЕКТА
class ProjectFile(TimestampMixin, Base):
    __tablename__ = "project_files"

    # id, created_at, updated_at подтягиваются из миксина
    filename: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(500))
    file_size: Mapped[Optional[int]] = mapped_column(sa.Integer)
    
    # Привязка файла к конкретной вкладке (категории)
    category: Mapped[FileCategory] = mapped_column(
        sa.Enum(FileCategory, name="filecategory"), 
        default=FileCategory.OVERVIEW
    )

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    project: Mapped["Project"] = relationship(back_populates="files")


class Task(TimestampMixin, Base):
    __tablename__ = "tasks"
    
    # id, created_at, updated_at подтягиваются из миксина
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[Optional[str]] = mapped_column(Text)
    
    status: Mapped[TaskStatus] = mapped_column(
        sa.Enum(TaskStatus, name="taskstatus"), 
        default=TaskStatus.TODO
    )
    priority: Mapped[TaskPriority] = mapped_column(
        sa.Enum(TaskPriority, name="taskpriority"), 
        default=TaskPriority.MEDIUM
    )
    
    deadline: Mapped[Optional[date]] = mapped_column(sa.Date)
    estimated_hours: Mapped[Optional[float]] = mapped_column(Float)

    # Внешние ключи
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    creator_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    assignee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"))

    # Связи
    project: Mapped["Project"] = relationship(back_populates="tasks")
    creator: Mapped["Employee"] = relationship(foreign_keys=[creator_id])
    assignee: Mapped[Optional["Employee"]] = relationship(foreign_keys=[assignee_id])