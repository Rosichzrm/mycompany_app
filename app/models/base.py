from sqlalchemy import Column, Integer, DateTime
from sqlalchemy.sql import func

class TimestampMixin:
    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())