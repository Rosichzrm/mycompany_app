# app/models/auth_hr/leaveRequest_timeSheet.py
from datetime import date
from typing import Optional
from sqlalchemy import ForeignKey, String, Date, Float
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base
from app.models.base import TimestampMixin

class LeaveRequest(TimestampMixin, Base):
    __tablename__ = "leave_requests"
    
    # id, created_at, updated_at автоматически и правильно наследуются из TimestampMixin
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    
    leave_type: Mapped[Optional[str]] = mapped_column(String)  # Отпуск, Больничный, Отгул
    status: Mapped[str] = mapped_column(String, default="pending")  # pending, approved, rejected


class Timesheet(TimestampMixin, Base):
    __tablename__ = "timesheets"
    
    # id, created_at, updated_at автоматически и правильно наследуются из TimestampMixin
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    
    date: Mapped[date] = mapped_column(Date)
    hours_worked: Mapped[float] = mapped_column(Float, default=8.0)