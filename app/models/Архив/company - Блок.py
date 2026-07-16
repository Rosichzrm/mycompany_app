# app/models/company.py
from datetime import datetime
import enum
from typing import Any, Optional
import sqlalchemy as sa
from sqlalchemy import String, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
# Импортируем таблицу связи, чтобы SQLAlchemy знала о ней при построении отношений
from app.models.inventory import inventory_commission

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

    # Двунаправленная связь «Один ко многим»
    employees: Mapped[list["Employee"]] = relationship(back_populates="department")


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String)
    
    first_name: Mapped[str] = mapped_column(String)
    last_name: Mapped[str] = mapped_column(String)
    
    # Перевели с Column на Mapped. Optional делает поле Nullable автоматически
    middle_name: Mapped[Optional[str]] = mapped_column(String)
    email: Mapped[str] = mapped_column(String, unique=True, index=True)
    
    # Boolean в v2.0 мапится напрямую через тип bool
    is_active: Mapped[bool] = mapped_column(default=True)
    
    # ТЕХНИЧЕСКАЯ РОЛЬ (для проверки Depends на бэкенде)
    role: Mapped[UserRole] = mapped_column(
        sa.Enum(UserRole, name="userrole", create_type=False),
        default=UserRole.CLERK
    )
    
    # Перевели с Column на Mapped
    position: Mapped[Optional[str]] = mapped_column(String(150))
 
    last_seen: Mapped[Optional[datetime]] = mapped_column(sa.DateTime)
    
    # Внешний ключ и связь с департаментом
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"))
    department: Mapped[Optional["Department"]] = relationship(back_populates="employees")
    
    # Связь «Многие ко многим» через таблицу inventory_commission.
    # Типизируем как list["InventorySession"], строковое имя класса в кавычках.
    inventory_sessions: Mapped[list["InventorySession"]] = relationship(
        secondary=inventory_commission,
        viewonly=True  # Управляем связью со стороны InventorySession
    )


class SystemSetting(Base):
    __tablename__ = "system_settings"

    # Полностью перевели модель системных настроек на синтаксис v2.0
    id: Mapped[int] = mapped_column(primary_key=True)
    setting_key: Mapped[str] = mapped_column(String, unique=True) # "company_info", "file_storage"
    value: Mapped[dict[str, Any]] = mapped_column(JSON)            # Структурированные данные настроек