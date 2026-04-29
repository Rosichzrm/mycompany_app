from sqlalchemy import Column, Integer, String, ForeignKey, DateTime, Text, Boolean, Float
from sqlalchemy.orm import relationship
from app.models.base import TimestampMixin
from app.core.database import Base

class Department(Base, TimestampMixin):
    __tablename__ = "departments"

    name = Column(String, nullable=False, unique=True)
    description = Column(String)

    # Связь: один отдел может иметь много сотрудников
    employees = relationship("Employee", back_populates="department")

class Employee(Base, TimestampMixin):
    __tablename__ = "employees"

    first_name = Column(String, nullable=False)
    last_name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    
    department_id = Column(Integer, ForeignKey("departments.id"))
    
    # Обратная связь
    department = relationship("Department", back_populates="employees")