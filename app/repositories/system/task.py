from typing import Optional
from sqlalchemy import select
from app.models import Task, TaskStatus
from app.repositories.base import BaseRepository

class TaskRepository(BaseRepository[Task]):
    model = Task

    async def update_status(self, task_id: int, new_status: TaskStatus) -> Optional[Task]:
        """Обновляет статус задачи на Канбан-доске через flush (без commit)"""
        # Использование db.get() мгновенно найдет задачу в памяти текущей сессии
        task = await self.db.get(Task, task_id)
        if task:
            task.status = new_status
            await self.db.flush()
        return task