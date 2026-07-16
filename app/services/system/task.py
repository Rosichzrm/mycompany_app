# app\services\system\task.py
from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories import TaskRepository
from app.models import Task, TaskStatus

class TaskService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.task_repo = TaskRepository(db)

    async def move_task_status(self, task_id: int, new_status: TaskStatus) -> Task:
        """Бизнес-логика изменения статуса задачи на Канбан-доске."""
        try:
            task = await self.task_repo.update_status(task_id, new_status)
            if not task:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Задача не найдена")
            
            await self.db.commit()
            return task
        except HTTPException:
            await self.db.rollback()
            raise
        except Exception:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Ошибка при обновлении статуса задачи"
            )