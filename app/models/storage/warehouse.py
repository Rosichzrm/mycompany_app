# app/models/storage/warehouse.py
import enum
from typing import Optional
from sqlalchemy import ForeignKey, String, UniqueConstraint, Numeric, Boolean, Float
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.ext.hybrid import hybrid_property 

from app.core.database import Base
from app.models.base import TimestampMixin


class WriteOffReason(enum.Enum):
    PRODUCTION = "Выдача в производство"
    DEFECT = "Обнаружен брак / Повреждение ТМЦ"
    SHORTAGE = "Выявленная недостача по инвентаризации"
    WEAR_AND_TEAR = "Естественный износ"
    LIQUIDATION = "Списание при ликвидации склада / подразделения"


class Warehouse(TimestampMixin, Base):
    __tablename__ = "warehouses"

    # id, created_at, updated_at наследуются из TimestampMixin
    name: Mapped[str] = mapped_column(String, unique=True)
    is_active: Mapped[bool] = mapped_column(default=True)
    
    stocks: Mapped[list["Stock"]] = relationship(back_populates="warehouse")


class Material(TimestampMixin, Base):
    __tablename__ = "materials"

    name: Mapped[str] = mapped_column(String, unique=True)
    unit: Mapped[Optional[str]] = mapped_column(String)
    min_stock: Mapped[float] = mapped_column(Float, default=0.0)

    stocks: Mapped[list["Stock"]] = relationship(
        back_populates="material", 
        cascade="all, delete-orphan"
    )
    transactions: Mapped[list["MaterialTransaction"]] = relationship(
        back_populates="material",
        order_by="MaterialTransaction.created_at",
    )

    @hybrid_property
    def total_quantity(self) -> float:
        """Считает сумму остатков на уровне Python (в шаблонах Jinja2)"""
        if not self.stocks:
            return 0.0
        return sum(s.amount for s in self.stocks)


class Stock(TimestampMixin, Base):
    __tablename__ = "stocks"
    __table_args__ = (
        UniqueConstraint("material_id", "warehouse_id", name="uq_stock_material_warehouse"),
    )

    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    
    # Сохраняем логику типа Numeric с возвратом float (asdecimal=False)
    amount: Mapped[float] = mapped_column(Numeric(10, 3, asdecimal=False), default=0.0)

    material: Mapped["Material"] = relationship(back_populates="stocks")
    warehouse: Mapped["Warehouse"] = relationship(back_populates="stocks")

    @property
    def warehouse_name(self) -> str:
        return self.warehouse.name if self.warehouse else "Неизвестный склад"


class MaterialTransaction(TimestampMixin, Base):
    __tablename__ = "material_transactions"

    material_id: Mapped[int] = mapped_column(ForeignKey("materials.id"), index=True)
    type: Mapped[str] = mapped_column(String)
    quantity: Mapped[float] = mapped_column(Numeric(10, 3, asdecimal=False))

    act_number: Mapped[Optional[str]] = mapped_column(String)  # Номер акта списания
    reason: Mapped[Optional[str]] = mapped_column(String)      # Обоснование
    warehouse_id: Mapped[Optional[int]] = mapped_column(ForeignKey("warehouses.id"))

    material: Mapped["Material"] = relationship(back_populates="transactions")
    warehouse: Mapped[Optional["Warehouse"]] = relationship()
    
    
class WarehouseDeleteRequest(TimestampMixin, Base):
    __tablename__ = "warehouse_delete_requests"

    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id", ondelete="CASCADE"))
    requester_id: Mapped[int] = mapped_column(ForeignKey("employees.id"))
    
    document_type: Mapped[str] = mapped_column(String)  # "TORG_13" или "ACT_WRITE_OFF"
    target_warehouse_id: Mapped[Optional[int]] = mapped_column(ForeignKey("warehouses.id"))
    reason_type: Mapped[Optional[str]] = mapped_column(String)  # "Брак", "Сверх-расход"
    description: Mapped[Optional[str]] = mapped_column(String)
    is_approved: Mapped[bool] = mapped_column(default=False)
    status: Mapped[str] = mapped_column(default="pending")  # pending, approved, rejected

    warehouse: Mapped["Warehouse"] = relationship(foreign_keys=[warehouse_id])
    target_warehouse: Mapped[Optional["Warehouse"]] = relationship(foreign_keys=[target_warehouse_id])
    requester: Mapped["Employee"] = relationship()
    
