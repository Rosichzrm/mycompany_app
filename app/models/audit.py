from datetime import datetime
from sqlalchemy import Column, Integer, ForeignKey, String, JSON, DateTime 
from sqlalchemy.orm import relationship
from app.core.database import Base
from app.models.base import TimestampMixin

class AuditLog(Base, TimestampMixin):
    __tablename__ = "audit_logs"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("employees.id"), nullable=True) # Кто совершил действие
    operator_fio = Column(String, nullable=False)   # Фиксируем ФИО на момент операции (на случай удаления юзера)
    operator_role = Column(String, nullable=False)  # Должность/Роль на момент операции
    action = Column(String, nullable=False)  #  Тип действия: "CREATE_MATERIAL", "TRANSFER_STOCK", "INVENTORY_COMMIT"
    details = Column(String, nullable=True)         # Описание: "Утверждена ликвидация склада №3"
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    payload = Column(JSON, nullable=True)     # Срезы измененных данных для истории изменений

    user = relationship("Employee")
