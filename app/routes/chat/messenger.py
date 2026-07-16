# app/routes/chat/messenger.py

import jwt
from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Request, Depends, HTTPException, UploadFile, File, Form, status
from fastapi.responses import HTMLResponse, FileResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.templates import templates
# ФИКС: get_current_user оставляем для GET-страницы, а для сокета берем только константы ключей!
from app.core.security import get_current_user, SECRET_KEY, ALGORITHM
from app.models import Employee, ChatMessage, MessageStatus
from app.repositories import ChatRepository
from app.services import ChatService

router = APIRouter(prefix="/chat", tags=["Corporate Chat"])

class ChatConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket):
        self.active_connections.remove(websocket)

    async def broadcast_raw_html(self, html_content: str):
        for connection in self.active_connections:
            try:
                await connection.send_text(html_content)
            except Exception:
                pass

manager = ChatConnectionManager()

# Инициализатор сервис-слоя через Depends
def get_chat_service(db: AsyncSession = Depends(get_db)) -> ChatService:
    return ChatService(ChatRepository(db))


# 🚀 ИЗОЛИРОВАННАЯ ЗАВИСИМОСТЬ АВТОРИЗАЦИИ ДЛЯ WEBSOCKET:
# Она полностью повторяет алгоритм разбора кук из вашего security.py,
# но не трогает request.state, что на 100% ликвидирует ошибку 500!
async def get_chat_user(websocket: WebSocket, db: AsyncSession = Depends(get_db)) -> Employee:
    # Вытаскиваем куки из заголовков HTTP-хендшейка сокета
    cookie_header = websocket.headers.get("cookie", "")
    token = None
    
    if "access_token=" in cookie_header:
        for cookie in cookie_header.split(";"):
            cookie = cookie.strip()
            if cookie.startswith("access_token="):
                # Извлекаем чистую строку JWT-токена
                token = cookie.split("=")[1]
                break

    if not token:
        await websocket.close(code=1008)
        raise WebSocketDisconnect()
        
    try:
        # Декодируем токен силами установленной в проекте pyjwt
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            await websocket.close(code=1008)
            raise WebSocketDisconnect()
            
        # Загружаем сотрудника с предзагрузкой связей для стабильности
        stmt = select(Employee).where(Employee.id == int(user_id))
        result = await db.execute(stmt)
        user = result.scalars().first()
    except Exception:
        await websocket.close(code=1008)
        raise WebSocketDisconnect()

    if not user or not user.is_active:
        await websocket.close(code=1008)
        raise WebSocketDisconnect()
        
    return user


@router.get("", response_class=HTMLResponse)
async def get_chat_page(
    request: Request,
    current_user: Employee = Depends(get_current_user), # Для обычной страницы ваш старый геттер работает отлично!
    service: ChatService = Depends(get_chat_service),
    db: AsyncSession = Depends(get_db)
):
    """Открытие чата с фиксацией метки прочтения и передачей таймстампа в Jinja2"""
    history = await service.get_history_context()
    last_read_timestamp = current_user.chat_last_read
    current_user.chat_last_read = datetime.now(timezone.utc)
    await db.commit()

    return templates.TemplateResponse(
        request=request,
        name="chat/chat_page.html",
        context={
            "request": request,
            "current_user": current_user,
            "history": history,
            "last_read_timestamp": last_read_timestamp
        }
    )


@router.post("/upload-attachment", response_class=HTMLResponse)
async def upload_chat_attachment(
    request: Request,
    message_text: str = Form(default=None),
    files: List[UploadFile] = File(default=[]),
    db: AsyncSession = Depends(get_db),
    current_user: Employee = Depends(get_current_user)
):
    """Прием тяжелых файлов-вложений и сообщений из multipart-формы чата"""
    service = ChatService(ChatRepository(db))
    text_content = message_text.strip() if message_text else None
    active_files = [f for f in files if f.filename]

    if not active_files:
        if not text_content:
            return HTMLResponse(content="")
        new_msg = await service.process_text_message(current_user.id, text_content)
        new_msg.sender = current_user
        rendered_html = templates.get_template("chat/partials/chat_message_bubble.html").render({"msg": new_msg})
        await manager.broadcast_raw_html(rendered_html)
    else:
        for idx, file in enumerate(active_files):
            current_text = text_content if idx == 0 else None
            new_msg = await service.process_file_attachment(
                sender_id=current_user.id,
                file=file,
                text=current_text
            )
            new_msg.sender = current_user
            rendered_html = templates.get_template("chat/partials/chat_message_bubble.html").render({"msg": new_msg})
            await manager.broadcast_raw_html(rendered_html)

    return HTMLResponse(content="")


@router.get("/download/{message_id}")
async def download_chat_file(
    message_id: int,
    service: ChatService = Depends(get_chat_service),
    current_user: Employee = Depends(get_current_user)
):
    """Защищенная выгрузка вложений"""
    msg = await service.get_attachment_file(message_id)
    if not msg or not msg.file_path:
        raise HTTPException(status_code=404, detail="Вложение чата не найдено на сервере")
    return FileResponse(path=msg.file_path, filename=msg.file_name)


# =========================================================================
# ИСПРАВЛЕННЫЙ WEBSOCKET ЭНДПОИНТ (СВЯЗАН С get_chat_user)
# =========================================================================
@router.websocket("/ws")
async def websocket_endpoint(
    websocket: WebSocket,
    db: AsyncSession = Depends(get_db),
    # 🚀 СТРОГИЙ ФИКС: Перевели сокет на чистую изолированную зависимость авторизации!
    current_user: Employee = Depends(get_chat_user)
):
    """Реактивный WebSocket-контур, очищенный от ручной работы с сессиями и куками"""
    # Одобряем соединение через менеджер
    await manager.connect(websocket)
    service = ChatService(ChatRepository(db))

    try:
        # Сервис фиксирует прочтение входящих и вещает пакет зеленых галочек авторам сообщений
        trigger_read_html = await service.handle_user_entry_and_get_read_ticks(current_user.id)
        if trigger_read_html:
            await manager.broadcast_raw_html(trigger_read_html)
    except Exception as e:
        print(f"⚠️ Статусы истории не обновлены: {e}")

    try:
        while True:
            data = await websocket.receive_json()
            message_text = data.get("message_text") or data.get("message") or ""
            message_text = str(message_text).strip()

            if not message_text:
                continue

            new_msg = await service.process_text_message(current_user.id, message_text)

            if len(manager.active_connections) > 1:
                new_msg.status = MessageStatus.READ
                await db.commit()
            else:
                new_msg.status = MessageStatus.SENT
                await db.commit()                

            new_msg.sender = current_user

            rendered_html = templates.get_template("chat/partials/chat_message_bubble.html").render({
                "msg": new_msg
            })
            await manager.broadcast_raw_html(rendered_html)

    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as e:
        print(f"❌ Сбой цикла WebSocket: {e}")
        manager.disconnect(websocket)
        await websocket.close(code=1011)