# app/models/storage/inventory.py
from datetime import datetime, date
from typing import Any, Optional
import sqlalchemy as sa
from sqlalchemy import Table, ForeignKey, String, Float, Boolean, Date, JSON, Column, Integer
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from app.models.base import TimestampMixin

# 1. Внутри конструкции Table ВСЕГДА используется Column, а не mapped_column
inventory_commission = Table(
    "inventory_commission",
    Base.metadata,
    Column("session_id", Integer, ForeignKey("inventory_sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("employee_id", Integer, ForeignKey("employees.id"), primary_key=True),
    Column("is_signed", Boolean, default=False, nullable=False),
    Column("signed_at", sa.DateTime(timezone=True), nullable=True)
)


class InventorySession(TimestampMixin, Base):
    __tablename__ = "inventory_sessions"
    
    # id, created_at и updated_at наследуются из TimestampMixin автоматически
    
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    creator_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    status: Mapped[str] = mapped_column(String(50), default="active")
    
    # Внешний ключ связи с приказом
    order_id: Mapped[Optional[int]] = mapped_column(ForeignKey("inventory_orders.id"))

    # Двунаправленные связи (строгая типизация)
    order: Mapped[Optional["InventoryOrder"]] = relationship(back_populates="sessions")
    items: Mapped[list["InventoryItem"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("inventory_sessions.id"))
    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"))
    
    # Float в Python мапится напрямую в float
    book_amount: Mapped[float] = mapped_column(Float)  # Сколько было в системе
    fact_amount: Mapped[float] = mapped_column(Float)  # Сколько нашли по факту
    
    session: Mapped["InventorySession"] = relationship(back_populates="items")
    material: Mapped["Material"] = relationship()


class InventoryOrder(TimestampMixin, Base):
    __tablename__ = "inventory_orders"
    
    # id, created_at и updated_at наследуются из TimestampMixin автоматически
    
    order_number: Mapped[str] = mapped_column(String(100), unique=True)
    order_date: Mapped[date] = mapped_column(Date)
    
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    chairman_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    
    # JSON типизируем как список элементов любого типа
    commission_members: Mapped[list[Any]] = mapped_column(JSON, default=list)
    
    scan_path: Mapped[Optional[str]] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(default=True)

    # Связи
    sessions: Mapped[list["InventorySession"]] = relationship(back_populates="order")
    warehouse: Mapped["Warehouse"] = relationship()
