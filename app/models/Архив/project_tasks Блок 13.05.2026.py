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

class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    address: Mapped[str | None] = mapped_column(String(500))
    description: Mapped[str | None] = mapped_column(Text)
    
    # НОВЫЕ ПОЛЯ: Договор подряда
    contract_number: Mapped[str | None] = mapped_column(String(100)) # Номер договора
    contract_date: Mapped[Date | None] = mapped_column(Date)         # Дата договора
    contract_price: Mapped[float | None] = mapped_column(Float)      # Сумма договора
    
    start_date: Mapped[Date | None] = mapped_column(Date)
    deadline: Mapped[Date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String, default="active")

    # Связи
    tasks: Mapped[list["Task"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    files: Mapped[list["ProjectFile"]] = relationship(back_populates="project", cascade="all, delete-orphan")

# НОВАЯ МОДЕЛЬ ДЛЯ ФАЙЛОВ ОБЪЕКТА
class ProjectFile(Base, TimestampMixin):
    __tablename__ = "project_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False) # Оригинальное имя файла
    file_path: Mapped[str] = mapped_column(String(500), nullable=False) # Путь на диске/сервере
    file_size: Mapped[int | None] = mapped_column(Integer)             # Размер в байтах

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    
    # Связь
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