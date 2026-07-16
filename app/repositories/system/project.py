# app\repositories\project.py
from typing import Optional, Sequence
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.models import Project, Task, ProjectFile, FileCategory
from app.repositories.base import BaseRepository

class ProjectRepository(BaseRepository[Project]):
    model = Project

    async def get_project_board_data(self, project_id: int) -> Optional[Project]:
        """Загружает проект, файлы и все задачи с данными исполнителей/создателей"""
        stmt = (
            select(Project)
            .where(Project.id == project_id)
            .options(
                selectinload(Project.files),
                selectinload(Project.tasks).selectinload(Task.assignee),
                selectinload(Project.tasks).selectinload(Task.creator)
            )
        )
        return await self.db.scalar(stmt)

    async def add_project_file(self, filename: str, file_path: str, file_size: int, category: FileCategory, project_id: int) -> ProjectFile:
        """Регистрация метаданных файла в БД через flush (без commit)"""
        db_file = ProjectFile(
            filename=filename, 
            file_path=file_path, 
            file_size=file_size, 
            category=category, 
            project_id=project_id
        )
        self.db.add(db_file)
        await self.db.flush()  # Выделяем ID, оставляя транзакцию открытой для Сервиса
        return db_file

    async def get_file_by_id(self, file_id: int) -> Optional[ProjectFile]:
        """Получение метаданных файла по его ID"""
        return await self.db.get(ProjectFile, file_id)

    async def delete_project_file(self, file_obj: ProjectFile) -> None:
        """Удаление метаданных файла из БД через flush (без commit)"""
        await self.db.delete(file_obj)
        await self.db.flush()
        
    async def get_all_with_tasks(self) -> Sequence[Project]:
        """Возвращает все проекты с предзагруженными задачами для списков"""
        stmt = (
            select(self.model)
            .options(selectinload(Project.tasks))
            .order_by(Project.id.desc())
        )
        return (await self.db.scalars(stmt)).all()