# app/services/chat/messenger.py
import os
import uuid
from typing import Optional, Tuple
from fastapi import UploadFile
from app.repositories import ChatRepository
from app.models import ChatMessage

class ChatService:
    """Сервис бизнес-логики валидации вложений и маршрутизации сообщений чата"""
    
    def __init__(self, repo: ChatRepository):
        self.repo = repo
        self.upload_dir = "uploads/chat_attachments"
        os.makedirs(self.upload_dir, exist_ok=True)

    async def get_history_context(self) -> list:
        """Получить предзагруженную историю"""
        return await self.repo.get_latest_messages(limit=50)

    async def get_attachment_file(self, message_id: int) -> Optional[ChatMessage]:
        """Получить вложение для скачивания сотрудником"""
        return await self.repo.get_by_id(message_id)

    async def process_text_message(self, sender_id: int, text: str) -> ChatMessage:
        """Бизнес-логика сохранения текстового сообщения"""
        msg = ChatMessage(sender_id=sender_id, message_text=text.strip())
        return await self.repo.save_message(msg)

    async def process_file_attachment(
        self, 
        sender_id: int, 
        file: UploadFile, 
        text: Optional[str] = None
    ) -> ChatMessage:
        """Бизнес-логика сохранения файла на диск и записи метаданных в СУБД"""
        # 1. Вычисляем безопасное уникальное имя файла для диска сервера
        file_extension = os.path.splitext(file.filename)[1]
        unique_filename = f"{uuid.uuid4().hex}{file_extension}"
        saved_path = os.path.join(self.upload_dir, unique_filename)

        # 2. Потоковое сохранение бинарных данных на физический накопитель
        file_content = await file.read()
        file_size = len(file_content)
        
        with open(saved_path, "wb") as f:
            f.write(file_content)

        # 3. Формируем доменную сущность
        msg = ChatMessage(
            sender_id=sender_id,
            message_text=text.strip() if text else None,
            file_name=file.filename,
            file_path=saved_path,
            file_size=file_size
        )
        
        # 4. Передаем на фиксацию в репозиторий
        return await self.repo.save_message(msg)
        
    async def handle_user_entry_and_get_read_ticks(self, current_user_id: int) -> str:
        """Бизнес-логика фиксации прочтения входящих и сборка пакета зеленых галочек для сокетов"""
        # 1. Проводим транзакцию массового прочтения чужих сообщений в базе
        await self.repo.mark_foreign_messages_as_read(current_user_id)
        
        # 2. Загружаем последнюю историю, чтобы перекрасить галочки на экранах авторов
        history_msgs = await self.repo.get_latest_messages(limit=50)
        
        trigger_read_html = ""
        for m in history_msgs:
            # Если это сообщение отправил НЕ текущий вошедший пользователь — значит, 
            # его отправил наш коллега, который сейчас сидит в сети и ждет зеленых галочек!
            if m.sender_id != current_user_id:
                trigger_read_html += (
                    f'<span id="msg-check-{m.id}" hx-swap-oob="true">'
                    f'<i class="bi bi-check-all text-success-bright fs-6 fw-bold" title="Прочитано коллегами"></i>'
                    f'</span>'
                )
            
        return trigger_read_html