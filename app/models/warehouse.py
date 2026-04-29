from sqlalchemy import Column, String, ForeignKey, Date, Text, Float, Enum, Integer
# from sqlalchemy.orm import relationship
from app.models.base import TimestampMixin
from app.core.database import Base

class Material(Base, TimestampMixin):
    __tablename__ = "materials"
    name = Column(String, nullable=False, unique=True)
    unit = Column(String) # шт, кг, м
    quantity = Column(Float, default=0.0)
    min_stock = Column(Float, default=0.0) # Минимальный остаток для уведомления