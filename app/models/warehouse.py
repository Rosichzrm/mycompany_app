from sqlalchemy import Column, String, ForeignKey, Float, Integer, DateTime
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.models.base import TimestampMixin
from app.core.database import Base

class Warehouse(Base, TimestampMixin):
    __tablename__ = "warehouses"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    
    # Связь с остатками на этом конкретном складе
    stocks = relationship("Stock", back_populates="warehouse")

class Stock(Base, TimestampMixin):
    __tablename__ = "stocks"
    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"))
    warehouse_id = Column(Integer, ForeignKey("warehouses.id"))
    amount = Column(Float, default=0.0)

    material = relationship("Material", back_populates="stocks")
    warehouse = relationship("Warehouse", back_populates="stocks")
    
    @property
    def warehouse_name(self):
        # Если склад по какой-то причине удален, вернем заглушку
        return self.warehouse.name if self.warehouse else "Неизвестный склад"

class MaterialTransaction(Base, TimestampMixin):
    __tablename__ = "material_transactions"
    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(Integer, ForeignKey("materials.id"))
    type = Column(String)  # 'arrival' (приход), 'departure' (списание), 'transfer'
    quantity = Column(Float)
    
    material = relationship("Material")

class Material(Base, TimestampMixin):
    __tablename__ = "materials"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False, unique=True)
    unit = Column(String) 
    min_stock = Column(Float, default=0.0)
    
    # Связи
    stocks = relationship("Stock", back_populates="material")
    
    @property
    def quantity(self):
        """Суммирует количество по всем складам"""
        return sum(s.amount for s in self.stocks) if self.stocks else 0.0

    @property
    def last_arrival(self):
        # Логика поиска даты будет в репозитории, пока оставим заглушку
        return "Не было"

    @property
    def last_departure(self):
        return "Не было"