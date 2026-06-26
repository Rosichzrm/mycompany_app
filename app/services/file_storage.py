import os
import re
import shutil
import anyio
from pathlib import Path
from fastapi import UploadFile
from datetime import datetime, timezone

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
    # Извлекаем только имя файла без путей и расширения (например, '../../test' -> 'test')
    base_name = path.stem 
    # Очищаем базовое имя от спецсимволов и точек
    clean_base = re.sub(r'[\\/*?:"<>|.]', "", base_name).strip().replace(" ", "_")
    
    # Извлекаем расширение (например, '.pdf') и очищаем его от уязвимостей
    extension = re.sub(r'[\\/*?:"<>|]', "", path.suffix).lower()
    
    if not clean_base:
        clean_base = "unnamed_file"
        
    return f"{clean_base}{extension}"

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
    # Защищенная фильтрация имени файла (защита от Path Traversal)
    safe_filename = sanitize_filename(upload_file.filename or "unnamed_file")
    
    # Шаблон: EXTERNAL_UPLOAD_DIR / [ID]. [Имя_Объекта] / [Категория_вкладки]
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

    # Неблокирующее сохранение файла порциями с помощью пула потоков
    await anyio.to_thread.run_sync(write_file_stream, upload_file, target_file_path)
    
    # Получаем размер сохраненного файла для записи в БД (модель ProjectFile)
    file_size = target_file_path.stat().st_size
    
    return target_file_path, file_size

def write_file_stream(upload_file: UploadFile, destination: Path):
    """Синхронная обертка над shutil для безопасного выполнения внутри пула anyio."""
    upload_file.file.seek(0)
    with open(destination, "wb") as buffer:
        shutil.copyfileobj(upload_file.file, buffer)

async def delete_file_from_storage(file_path: str | Path) -> bool:
    """
    Неблокирующее безопасное удаление физического файла с диска.
    Предотвращает зависание потоков при медленной работе дисковой подсистемы.
    """
    path = Path(file_path)
    if path.exists() and path.is_file():
        await anyio.to_thread.run_sync(os.remove, path)
        return True
    return False