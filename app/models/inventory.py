from sqlalchemy import Column, Integer, ForeignKey, String, Float, DateTime, Boolean, Table, Date, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import TimestampMixin
from datetime import datetime

# 1. Сначала объявляем таблицу связи (Association Table)
inventory_commission = Table(
    "inventory_commission",
    Base.metadata,
    Column("session_id", Integer, ForeignKey("inventory_sessions.id", ondelete="CASCADE"), primary_key=True),
    Column("employee_id", Integer, ForeignKey("employees.id"), primary_key=True),
    Column("is_signed", Boolean, default=False, nullable=False),
    Column("signed_at", DateTime, nullable=True)
)

class InventorySession(Base):
    __tablename__ = "inventory_sessions"
    
    id = Column(Integer, primary_key=True, index=True)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    creator_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    status = Column(String(50), default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Внешний ключ связи с приказом
    order_id = Column(Integer, ForeignKey("inventory_orders.id"), nullable=True)

    # Связь указывает на свойство "sessions" в классе InventoryOrder
    order = relationship("InventoryOrder", back_populates="sessions")
    
    # Остальные ваши связи (например, строки ТМЦ)
    items = relationship("InventoryItem", back_populates="session", cascade="all, delete-orphan")


class InventoryItem(Base):
    __tablename__ = "inventory_items"

    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("inventory_sessions.id"), nullable=False)
    material_id = Column(Integer, ForeignKey("materials.id"), nullable=False)
    book_amount = Column(Float, nullable=False)  # Сколько было в системе
    fact_amount = Column(Float, nullable=False)  # Сколько нашли по факту
    session = relationship("InventorySession", back_populates="items")

    material = relationship("Material")

class InventoryOrder(Base):
    __tablename__ = "inventory_orders"
    
    id = Column(Integer, primary_key=True, index=True)
    order_number = Column(String(100), unique=True, nullable=False)
    order_date = Column(Date, nullable=False)
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"), nullable=False)
    chairman_id = Column(Integer, ForeignKey("employees.id"), nullable=False)
    commission_members = Column(JSON, nullable=False, default=[])
    scan_path = Column(String(500), nullable=True)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Связь указывает на свойство "order" в классе InventorySession
    sessions = relationship("InventorySession", back_populates="order")
    warehouse = relationship("Warehouse")
