# app\services\document_flow\document_workflow.py
import hashlib
from datetime import datetime, timezone
from typing import Optional
from fastapi import UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованные импорты из наших новых доменных пакетов
from app.models import DocumentWorkflowStep, Document, AuditLog, Employee
from app.repositories import DocumentRepository
from app.services.system.file_storage import FileStorageService
from app.services.document_flow.notification import NotificationService

class DocumentWorkflowService:

    @staticmethod
    async def upload_external_document(
        db: AsyncSession,
        title: str,
        doc_type: str,
        file: UploadFile,
        creator_id: int
    ) -> Document:
        """Создает карточку документа, сохраняет файл и запускает движок маршрутов."""
        new_doc = Document(
            title=title,
            doc_type=doc_type,
            status="DRAFT",
            creator_id=creator_id
        )
        db.add(new_doc)
        await db.flush()  # Выделяем ID документа, не закрывая транзакцию

        await FileStorageService.save_file(
            db=db,
            file=file,
            entity_type="document",
            entity_id=new_doc.id
        )

        # Передаем сессию и объект для старта воркфлоу
        await DocumentWorkflowService.start_workflow(db, new_doc, creator_id)
        return new_doc

    @staticmethod
    async def start_workflow(db: AsyncSession, document: Document, creator_id: int) -> bool:
        """ИНИЦИАЛИЗАЦИЯ МАРШРУТА СЭД с записью в аудит-логи."""
        repo = DocumentRepository(db)

        # ОПТИМИЗАЦИЯ v2.0: Проверяем память сессии через db.get вместо тяжелого select().where()
        creator = await db.get(Employee, creator_id)
        fio = f"{creator.last_name} {creator.first_name}" if creator else "Система (СЭД)"
        role = creator.role.value if (creator and hasattr(creator.role, "value")) else str(creator.role if creator else "Система")

        template = await repo.get_active_route_template(document.doc_type)
        if not template:
            document.status = "APPROVED"
            db.add(AuditLog(
                user_id=creator_id,
                operator_fio=fio,
                operator_role=role,
                action="SED_AUTO_APPROVE",
                details=f"Документ ID {document.id} одобрен автоматически: шаблон отсутствует."
            ))
            await db.commit()
            return False

        step_templates = await repo.get_template_steps(template.id)
        if not step_templates:
            document.status = "APPROVED"
            await db.commit()
            return False

        for index, step_tmpl in enumerate(step_templates):
            live_step = DocumentWorkflowStep(
                document_id=document.id,
                step_order=step_tmpl.step_order,
                assigned_role=step_tmpl.assigned_role,
                assigned_user_id=step_tmpl.user_id,
                status="ACTIVE" if index == 0 else "PENDING"
            )
            db.add(live_step)

            if index == 0:
                await NotificationService.notify_new_task(
                    db=db, 
                    document_id=document.id, 
                    doc_title=document.title,
                    assigned_role=step_tmpl.assigned_role
                )

        document.status = "ON_APPROVAL"

        db.add(AuditLog(
            user_id=creator_id,
            operator_fio=fio,
            operator_role=role,
            action="SED_WORKFLOW_START",
            details=f"Запущен процесс СЭД '{template.name}' для документа ID {document.id}"
        ))

        await db.commit()
        return True

    @staticmethod
    async def process_step(
        db: AsyncSession,
        document_id: int,
        user_id: int,
        user_role: Any,  # Поддерживает как строки, так и объекты UserRole Enum
        action: str,
        comment: Optional[str] = None
    ) -> Document:
        """ЯДРО СУПЕР-МАРШРУТИЗАЦИИ: Обработка Approve/Reject с денормализацией логов."""
        repo = DocumentRepository(db)

        document = await repo.get_document_with_lock(document_id)
        if not document:
            raise ValueError("Документ не найден в СЭД")

        active_step = await repo.get_active_step(document_id)
        if not active_step:
            raise ValueError("Для данного документа нет активного шага согласования")

        # ОПТИМИЗАЦИЯ v2.0: db.get() исключает проблему N+1
        current_employee = await db.get(Employee, user_id)
        fio = f"{current_employee.last_name} {current_employee.first_name}" if current_employee else "Сотрудник СЭД"
        role = current_employee.role.value if (current_employee and hasattr(current_employee.role, "value")) else str(user_role)

        step_role_str = active_step.assigned_role.value if hasattr(active_step.assigned_role, "value") else str(active_step.assigned_role)
        user_role_str = user_role.value if hasattr(user_role, "value") else str(user_role)

        has_access = False
        if active_step.assigned_user_id and active_step.assigned_user_id == user_id:
            has_access = True
        elif step_role_str and step_role_str == user_role_str:
            has_access = True

        if not has_access:
            raise PermissionError("У вас нет права подписывать этот этап")

        active_step.action_by = user_id
        # СТРОГИЙ ФИКС: Используем timezone-aware время для PostgreSQL TIMESTAMPTZ
        active_step.action_at = datetime.now(timezone.utc)
        active_step.comment = comment

        if action == "REJECT":
            active_step.status = "REJECTED"
            document.status = "REJECTED"
            await repo.cancel_remaining_steps(document_id)

            return_step = DocumentWorkflowStep(
                document_id=document_id,
                step_order=active_step.step_order + 1,
                assigned_user_id=document.creator_id,
                status="ACTIVE",
                comment=f"Маршрут отклонен. Возвращено автору. Причина: {comment}"
            )
            db.add(return_step)

            db.add(AuditLog(
                user_id=user_id,
                operator_fio=fio,
                operator_role=role,
                action="SED_DOCUMENT_REJECT",
                details=f"Документ {document_id} отклонен. Возврат автору ID {document.creator_id}. Комментарий: '{comment}'"
            ))
            try:
                await NotificationService.notify_return_to_author(db, document.id, document.title, document.creator_id, "ОТКЛОНЕНО")
            except Exception as e:
                print(f" [СЛУЖБА УВЕДОМЛЕНИЙ] Не удалось отправить уведомление ⚠ автору: {e}")

        elif action == "APPROVE":
            active_step.status = "APPROVED"

            db.add(AuditLog(
                user_id=user_id,
                operator_fio=fio,
                operator_role=role,
                action="SED_DOCUMENT_APPROVE",
                details=f"Утвержден этап {active_step.step_order} для документа {document_id}"
            ))

            next_step = await repo.get_next_pending_step(document_id, active_step.step_order)
            if next_step:
                next_step.status = "ACTIVE"
                await NotificationService.notify_new_task(db, document.id, document.title, next_step.assigned_role)
            else:
                document.status = "SIGNED"
                final_step = DocumentWorkflowStep(
                    document_id=document_id,
                    step_order=active_step.step_order + 1,
                    assigned_user_id=document.creator_id,
                    status="ACTIVE",
                    comment="Документ успешно прошел все этапы и полностью подписан!"
                )
                db.add(final_step)

                db.add(AuditLog(
                    user_id=user_id,
                    operator_fio=fio,
                    operator_role=role,
                    action="SED_DOCUMENT_COMPLETE",
                    details=f"Маршрут СЭД полностью завершен для документа {document_id}"
                ))
                await NotificationService.notify_return_to_author(db, document.id, document.title, document.creator_id, "ПОДПИСАНО")

        await db.commit()
        return document