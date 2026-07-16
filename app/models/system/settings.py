# app/models/system/settings.py
from typing import Any
from sqlalchemy import String, JSON
from sqlalchemy.orm import Mapped, mapped_column
from app.core.database import Base

class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    setting_key: Mapped[str] = mapped_column(String, unique=True)  # Например: "company_info"
    value: Mapped[dict[str, Any]] = mapped_column(JSON)            # Данные настроек