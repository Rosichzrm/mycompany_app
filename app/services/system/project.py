# app\services\system\project.py
from fastapi import HTTPException, status, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories import ProjectRepository
from app.services.system.file_storage import save_file_to_external_storage, delete_file_from_storage
from app.models import Project, ProjectFile, FileCategory

class ProjectService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.project_repo = ProjectRepository(db)

    async def upload_project_file(
        self, 
        project_id: int, 
        file_category: FileCategory, 
        upload_file: UploadFile
    ) -> ProjectFile:
        """
        Бизнес-логика загрузки файла проекта. 
        Безопасно объединяет физическое сохранение на диск и запись метаданных в СУБД.
        """
        # 1. Проверяем, существует ли проект
        project = await self.project_repo.get_by_id(project_id)
        if not project:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Проект не найден")

        saved_path = None
        try:
            # 2. Асинхронно сохраняем физический файл на диск во внешнее хранилище
            saved_path, file_size = await save_file_to_external_storage(
                project_id=project.id,
                project_name=project.name,
                file_category=file_category.value if hasattr(file_category, 'value') else str(file_category),
                upload_file=upload_file
            )

            # 3. Регистрируем метаданные сохраненного файла в базе данных PostgreSQL
            db_file = await self.project_repo.add_project_file(
                filename=saved_path.name,
                file_path=str(saved_path),
                file_size=file_size,
                category=file_category,
                project_id=project.id
            )

            # 4. Фиксируем транзакцию только когда оба шага (диск + БД) завершены успешно
            await self.db.commit()
            return db_file

        except Exception:
            await self.db.rollback()
            # КОМПЕНСИРУЮЩЕЕ ДЕЙСТВИЕ: Избегаем утечки места на диске
            if saved_path:
                await delete_file_from_storage(saved_path)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Ошибка при загрузке и регистрации файла проекта"
            )

    async def delete_project_file(self, file_id: int) -> bool:
        """
        Бизнес-логика удаления файла проекта.
        Сначала удаляет метаданные из БД, затем стирает физический файл с диска.
        """
        file_meta = await self.project_repo.get_file_by_id(file_id)
        if not file_meta:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Файл не найден в базе данных")

        file_path_on_disk = file_meta.file_path
        try:
            # 1. Удаляем запись из базы данных (вызывается flush внутри репозитория)
            await self.project_repo.delete_project_file(file_meta)
            
            # 2. Удаляем физический файл с диска
            await delete_file_from_storage(file_path_on_disk)

            # 3. Закрываем транзакцию
            await self.db.commit()
            return True
        except Exception:
            await self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
                detail="Ошибка при удалении файла из системы"
            )