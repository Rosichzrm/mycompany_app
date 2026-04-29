from sqlalchemy import Column, String, ForeignKey, Date, Text, Float, Enum, Integer
from sqlalchemy.orm import relationship
from app.models.base import TimestampMixin
from app.core.database import Base
import enum

class TaskStatus(enum.Enum):
    TODO = "к выполнению"
    IN_PROGRESS = "в работе"
    DONE = "готово"

class Project(Base, TimestampMixin):
    __tablename__ = "projects"
    name = Column(String, nullable=False)
    description = Column(Text)
    start_date = Column(Date)
    deadline = Column(Date)
    
    tasks = relationship("Task", back_populates="project")

class Task(Base, TimestampMixin):
    __tablename__ = "tasks"
    title = Column(String, nullable=False)
    description = Column(Text)
    status = Column(Enum(TaskStatus), default=TaskStatus.TODO)
    
    project_id = Column(Integer, ForeignKey("projects.id"))
    assignee_id = Column(Integer, ForeignKey("employees.id")) # Исполнитель
    
    project = relationship("Project", back_populates="tasks")
    assignee = relationship("Employee")