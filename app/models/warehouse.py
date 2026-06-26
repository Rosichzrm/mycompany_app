import enum
from sqlalchemy import Column, Float, ForeignKey, String, UniqueConstraint, Numeric, select, Boolean, Date
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base
from app.models.base import TimestampMixin
from sqlalchemy.ext.hybrid import hybrid_property 

class Warehouse(Base, TimestampMixin):
    __tablename__ = "warehouses"

    name = Column(String, nullable=False, unique=True)
    is_active = Column(Boolean, default=True, nullable=False)
    stocks = relationship("Stock", back_populates="warehouse")


class Material(Base, TimestampMixin):
    __tablename__ = "materials"

    name = Column(String, nullable=False, unique=True)
    unit = Column(String)
    min_stock = Column(Float, default=0.0)

    stocks = relationship("Stock", back_populates="material", cascade="all, delete-orphan")
    transactions = relationship(
        "MaterialTransaction",
        back_populates="material",
        order_by="MaterialTransaction.created_at",
    )

    @hybrid_property
    def total_quantity(self) -> float:
        """Считает сумму остатков на уровне Python (в шаблонах Jinja2)"""
        if not self.stocks:
            return 0.0
        return sum(s.amount for s in self.stocks)



class Stock(Base, TimestampMixin):
    __tablename__ = "stocks"
    __table_args__ = (
        UniqueConstraint("material_id", "warehouse_id", name="uq_stock_material_warehouse"),
    )

    material_id = Column(ForeignKey("materials.id"), nullable=False, index=True)
    warehouse_id = Column(ForeignKey("warehouses.id"), nullable=False, index=True)
    amount = Column(Numeric(10, 3, asdecimal=False), default=0.0)

    material = relationship("Material", back_populates="stocks")
    warehouse = relationship("Warehouse", back_populates="stocks")

    @property
    def warehouse_name(self):
        return self.warehouse.name if self.warehouse else "Неизвестный склад"

class MaterialTransaction(Base, TimestampMixin):
    __tablename__ = "material_transactions"

    material_id = Column(ForeignKey("materials.id"), nullable=False, index=True)
    type = Column(String, nullable=False)
    quantity = Column(Numeric(10, 3, asdecimal=False), nullable=False)

    # Новые поля для строгого материального учета
    act_number = Column(String, nullable=True)   # Номер акта списания (Обязателен при departure)
    reason = Column(String, nullable=True)       # Обоснование / Статья расходов
    warehouse_id = Column(ForeignKey("warehouses.id"), nullable=True) # С какого склада ушло

    material = relationship("Material", back_populates="transactions")
    warehouse = relationship("Warehouse")
    
class WarehouseDeleteRequest(Base, TimestampMixin):
    __tablename__ = "warehouse_delete_requests"

    warehouse_id = Column(ForeignKey("warehouses.id", ondelete="CASCADE"), nullable=False)
    requester_id = Column(ForeignKey("employees.id"), nullable=False) # Кто просит (Кладовщик)
    
    # Новые поля для документооборота
    document_type = Column(String, nullable=False) # "TORG_13" (перемещение) или "ACT_WRITE_OFF" (списание)
    target_warehouse_id = Column(ForeignKey("warehouses.id"), nullable=True) # Куда везти по ТОРГ-13
    reason_type = Column(String, nullable=True) # "Брак", "Сверх-расход", "Перенос остатков"
    description = Column(String, nullable=True) # Текстовое примечание
    is_approved = Column(Boolean, default=False) # Одобрено ли бухгалтером/админом
    status = Column(String, default="pending") # pending, approved, rejected

    warehouse = relationship("Warehouse", foreign_keys=[warehouse_id])
    target_warehouse = relationship("Warehouse", foreign_keys=[target_warehouse_id])
    requester = relationship("Employee")
    
class WriteOffReason(enum.Enum):
    PRODUCTION = "Выдача в производство"                               # Выдача в производство (Пункт 14)
    DEFECT = "Обнаружен брак / Повреждение ТМЦ"                        # Обнаружен брак / Повреждение ТМЦ
    SHORTAGE = "Выявленная недостача по инвентаризации"                # Выявленная недостача по инвентаризации (Пункт 9)
    WEAR_AND_TEAR = "Естественный износ"                               # Естественный износ (актуально для спецодежды, Пункт 6)
    LIQUIDATION = "Списание при ликвидации склада / подразделения"     # Списание при ликвидации склада / подразделения
    
