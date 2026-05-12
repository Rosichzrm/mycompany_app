import sqlalchemy as sa
from sqlalchemy import String, ForeignKey, Boolean, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base  # Используем общую базу
import enum
from datetime import datetime

class UserRole(enum.Enum):
    SUPER_ADMIN = "SUPER_ADMIN"
    CHIEF_ENGINEER = "CHIEF_ENGINEER"
    ACCOUNTANT = "ACCOUNTANT"        # Бухгалтер
    WAREHOUSE_KEEPER = "WAREHOUSE_KEEPER"   # Кладовщик
    SUPPLY_OFFICER = "SUPPLY_OFFICER"        # Снабженец
    PTO_HEAD = "PTO_HEAD"           # ПТО (Начальник)
    PTO_ENGINEER = "PTO_ENGINEER"   # ПТО (инженеры)
    CLERK = "CLERK"                  # Делопроизводитель
    PRODUCTION_MASTER = "PRODUCTION_MASTER"     # Мастера цехов

class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(String)

    employees: Mapped[list["Employee"]] = relationship(back_populates="department")

class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String, nullable=False)
    
    first_name: Mapped[str] = mapped_column(String, nullable=False)
    last_name: Mapped[str] = mapped_column(String, nullable=False)
    email: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    role: Mapped[UserRole] = mapped_column(
        sa.Enum(UserRole, name="userrole", create_type=False),
        default=UserRole.CLERK
    )
 
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    
    # РАСКОММЕНТИРУЙТЕ ЭТИ СТРОКИ:
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    department: Mapped["Department | None"] = relationship(back_populates="employees")