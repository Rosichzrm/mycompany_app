# app/repositories/system/settings.py
from typing import Optional
from sqlalchemy import select
from app.models import SystemSetting
from app.repositories.base import BaseRepository

class SystemSettingRepository(BaseRepository[SystemSetting]):
    model = SystemSetting

    async def get_by_key(self, setting_key: str) -> Optional[SystemSetting]:
        """Поиск системной настройки по её уникальному ключу"""
        stmt = select(SystemSetting).where(SystemSetting.setting_key == setting_key)
        return await self.db.scalar(stmt)