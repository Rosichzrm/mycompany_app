# app\services\document_flow\notification.py
import logging
from sqlalchemy.ext.asyncio import AsyncSession

# Настройка именованного логгера для подсистемы документооборота ERP
logger = logging.getLogger("erp_sed_notifications")


class NotificationService:
    @staticmethod
    async def notify_new_task(
        db: AsyncSession, 
        document_id: int, 
        doc_title: str, 
        assigned_role: str
    ) -> None:
        """Шина уведомлений СЭД. Сигнализирует о поступлении новой задачи на этап согласования."""
        notification_text = (
            f"🚨 СЭД: Поступила задача по документу '{doc_title}' "
            f"(ID: {document_id}) для роли: {assigned_role}"
        )
        logger.info(notification_text)
        print(f"\n🔔 [УВЕДОМЛЕНИЕ] {notification_text}\n")

    @staticmethod
    async def notify_return_to_author(
        db: AsyncSession, 
        document_id: int, 
        doc_title: str, 
        creator_id: int, 
        status_text: str
    ) -> None:
        """Шина уведомлений СЭД. Сигнализирует автору об изменении статуса или возврате его документа."""
        notification_text = (
            f"↩️ СЭД: Документ '{doc_title}' (ID: {document_id}) "
            f"отклонен и возвращен автору (ID создателя: {creator_id}). "
            f"Статус: {status_text}"
        )
        logger.info(notification_text)
        # Исправлена опечатка в теге логирования
        print(f"\n🔔 [УВЕДОМЛЕНИЕ ОБ ОТКАЗЕ] {notification_text}\n")