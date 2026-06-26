import sqlalchemy as sa
from sqlalchemy import String, ForeignKey, Boolean, DateTime, JSON, Column, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base  # Используем общую базу
from app.models.inventory import inventory_commission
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
    middle_name = Column(String, nullable=True)
    email: Mapped[str] = mapped_column(String, unique=True, index=True, nullable=False)
    
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # ТЕХНИЧЕСКАЯ РОЛЬ (для проверки Depends на бэкенде)
    role: Mapped[UserRole] = mapped_column(
        sa.Enum(UserRole, name="userrole", create_type=False),
        default=UserRole.CLERK
    )
    # КАДРОВАЯ ДОЛЖНОСТЬ (Новая сущность, текстовое описание для документов)
    position = Column(String(150), nullable=True)
 
    last_seen: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    
    # РАСКОММЕНТИРУЙТЕ ЭТИ СТРОКИ:
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    department: Mapped["Department | None"] = relationship(back_populates="employees")
    
    # Обратная связь: список всех инвентаризаций, где сотрудник назначен членом комиссии
    inventory_sessions = relationship(
        "InventorySession", 
        secondary="inventory_commission",
        viewonly=True # Указываем viewonly, так как управлять связью будем со стороны InventorySession
    )
    
class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True)
    setting_key = Column(String, unique=True, nullable=False) # Например: "company_info", "file_storage", "app_branding"
    value = Column(JSON, nullable=False)                       # Структурированные данные настроек