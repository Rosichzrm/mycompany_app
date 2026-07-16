# app\services\system\file_storage.py
import os
import re
import shutil
import anyio
import hashlib
from pathlib import Path
from fastapi import UploadFile
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованный импорт моделей из обновленного доменного пакета
from app.models import Attachment

# Чтение базовой директории из .env. По умолчанию папка /storage в корне проекта
EXTERNAL_UPLOAD_DIR = Path(os.getenv("EXTERNAL_UPLOAD_DIR", "./storage")).resolve()


def sanitize_folder_name(name: str) -> str:
    """Очищает имена папок от опасных спецсимволов ОС."""
    clean_name = re.sub(r'[\\/*?:"<>|]', "", name)
    return clean_name.strip().replace(" ", "_")


def sanitize_filename(filename: str) -> str:
    """
    Защищает от Path Traversal. 
    Изолирует расширение файла и очищает только его базовое имя.
    """
    path = Path(filename)
    base_name = path.stem
    clean_base = re.sub(r'[\\/*?:"<>|.]', "", base_name).strip().replace(" ", "_")
    extension = re.sub(r'[\\/*?:"<>|]', "", path.suffix).lower()
    
    if not clean_base:
        clean_base = "unnamed_file"
        
    return f"{clean_base}{extension}"


def write_file_stream(upload_file: UploadFile, destination: Path) -> None:
    """Синхронная обертка над shutil для безопасного выполнения внутри пула anyio."""
    upload_file.file.seek(0)
    with open(destination, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)


def _write_bytes_sync(destination: Path, content: bytes) -> None:
    """Вспомогательная синхронная функция для записи байт, вызываемая через пул потоков anyio."""
    with open(destination, "wb") as f:
        f.write(content)


async def save_file_to_external_storage(
    project_id: int,
    project_name: str,
    file_category: str,
    upload_file: UploadFile
) -> tuple[Path, int]:
    """
    Генерирует защищенный путь согласно ТЗ, исключает дубликаты,
    асинхронно записывает файл на диск и возвращает (Path, file_size).
    """
    safe_project_name = sanitize_folder_name(project_name)
    safe_filename = sanitize_filename(upload_file.filename or "unnamed_file")
    
    target_directory = EXTERNAL_UPLOAD_DIR / f"{project_id}. {safe_project_name}" / file_category
    
    # Создание директорий без блокировки основного потока событий (через anyio)
    await anyio.to_thread.run_sync(os.makedirs, target_directory, 0o755, True)
    
    target_file_path = target_directory / safe_filename
    
    # ЛОГИКА ИСКЛЮЧЕНИЯ ДУБЛИКАТОВ:
    if target_file_path.exists():
        path = Path(safe_filename)
        suffix = datetime.now(timezone.utc).strftime("%H%M%S")
        new_filename = f"{path.stem}_{suffix}{path.suffix}"
        target_file_path = target_directory / new_filename
        
    await anyio.to_thread.run_sync(write_file_stream, upload_file, target_file_path)
    file_size = target_file_path.stat().st_size
    
    return target_file_path, file_size


async def delete_file_from_storage(file_path: str | Path) -> bool:
    """Неблокирующее безопасное удаление физического файла с диска через пул anyio."""
    path = Path(file_path)
    if path.exists() and path.is_file():
        await anyio.to_thread.run_sync(os.remove, path)
        return True
    return False


class FileStorageService:
    @staticmethod
    async def save_file(
        db: AsyncSession,
        file: UploadFile,
        entity_type: str,
        entity_id: int,
        upload_dir: str = "storage/"
    ) -> Attachment:
        """
        Универсальный контент-менеджер ERP.
        Хэширует, асинхронно сохраняет на диск и связывает файл с переданной сущностью.
        """
        # 1. Вычисляем SHA-256 хэш безопасности без блокировки
        file_content = await file.read()
        file_hash = hashlib.sha256(file_content).hexdigest()
        await file.seek(0)
        
        # 2. Переводим работу с путями на безопасный pathlib.Path (защита от Path Traversal)
        base_path = Path(upload_dir).resolve()
        safe_entity_type = sanitize_folder_name(entity_type)
        target_dir = base_path / safe_entity_type
        
        # ФИКС БАГА БЛОКИРОВКИ: выносим создание папок в пул потоков anyio
        await anyio.to_thread.run_sync(os.makedirs, target_dir, 0o755, True)
        
        # 3. Генерируем уникальное имя файла на базе хэша
        safe_original_name = sanitize_filename(file.filename or "unnamed_file")
        file_extension = Path(safe_original_name).suffix
        unique_name = f"{entity_id}_{file_hash[:12]}{file_extension}"
        file_path = target_dir / unique_name
        
        # 4. ФИКС БАГА БЛОКИРОВКИ: Асинхронно пишем байты на диск через anyio пул
        await anyio.to_thread.run_sync(_write_bytes_sync, file_path, file_content)
        
        # 5. Генерируем сквозную запись Attachment под правила SQLAlchemy 2.0
        attachment = Attachment(
            file_name=safe_original_name,
            file_path=str(file_path),
            file_size=len(file_content),
            file_hash=file_hash,
            entity_type=safe_entity_type,
            entity_id=entity_id
        )
        db.add(attachment)
        await db.flush()  # Выделяем ID вложения, транзакция остается открытой для Unit of Work
        
        return attachment