from sqlalchemy import Column, String, ForeignKey, Date, Text, Float, Enum, Integer
from sqlalchemy.orm import relationship
from app.models.base import TimestampMixin
from app.core.database import Base

class LeaveRequest(Base, TimestampMixin):
    __tablename__ = "leave_requests"
    employee_id = Column(Integer, ForeignKey("employees.id"))
    start_date = Column(Date, nullable=False)
    end_date = Column(Date, nullable=False)
    leave_type = Column(String) # Отпуск, Больничный, Отгул
    status = Column(String, default="pending") # pending, approved, rejected

class Timesheet(Base, TimestampMixin):
    __tablename__ = "timesheets"
    employee_id = Column(Integer, ForeignKey("employees.id"))
    date = Column(Date, nullable=False)
    hours_worked = Column(Float, default=8.0)