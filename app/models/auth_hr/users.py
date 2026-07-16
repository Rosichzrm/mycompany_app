# app/models/auth_hr/users.py
import enum
from datetime import datetime
from typing import Optional
import sqlalchemy as sa
from sqlalchemy import String, ForeignKey, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
# Таблица связи для инвентаризации
from app.models.storage.inventory import inventory_commission

class UserRole(enum.Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    CHIEF_ENGINEER = "CHIEF_ENGINEER"
    ACCOUNTANT = "ACCOUNTANT"                # Бухгалтер
    WAREHOUSE_KEEPER = "WAREHOUSE_KEEPER"   # Кладовщик
    SUPPLY_OFFICER = "SUPPLY_OFFICER"        # Снабженец
    PTO_HEAD = "PTO_HEAD"                   # ПТО (Начальник)
    PTO_ENGINEER = "PTO_ENGINEER"           # ПТО (инженеры)
    CLERK = "CLERK"                          # Делопроизводитель
    PRODUCTION_MASTER = "PRODUCTION_MASTER"  # Мастера цехов


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, unique=True)
    description: Mapped[Optional[str]] = mapped_column(String)

    employees: Mapped[list["Employee"]] = relationship(back_populates="department")


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String)
    
    first_name: Mapped[str] = mapped_column(String)
    last_name: Mapped[str] = mapped_column(String)
    middle_name: Mapped[Optional[str]] = mapped_column(String)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    
    is_active: Mapped[bool] = mapped_column(default=True)
    
    role: Mapped[UserRole] = mapped_column(
        sa.Enum(UserRole, name="userrole", create_type=False),
        default=UserRole.CLERK
    )
    
    position: Mapped[Optional[str]] = mapped_column(String(150))
    last_seen: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"))
    department: Mapped[Optional["Department"]] = relationship(back_populates="employees")
    
    inventory_sessions: Mapped[list["InventorySession"]] = relationship(
        secondary=inventory_commission,
        viewonly=True
    )
    
    chat_last_read: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)