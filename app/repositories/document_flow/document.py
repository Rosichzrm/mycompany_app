# app/repositories/document.py
from typing import Optional, Sequence, Any
from sqlalchemy import select, or_, func, update
from sqlalchemy.orm import joinedload
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованный импорт моделей после нашей реструктуризации доменов
from app.models import Document, DocumentWorkflowStep, RouteTemplate, RouteStepTemplate

class DocumentRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_active_step(self, document_id: int) -> Optional[DocumentWorkflowStep]:
        """Находит текущий активный шаг согласования для документа."""
        # В v2.0 множественные .where() автоматически работают как AND
        stmt = (
            select(DocumentWorkflowStep)
            .where(DocumentWorkflowStep.document_id == document_id)
            .where(DocumentWorkflowStep.status == "ACTIVE")
        )
        return await self.db.scalar(stmt)

    async def get_document_with_lock(self, document_id: int) -> Optional[Document]:
        """Блокирует документ (FOR UPDATE) для предотвращения race conditions."""
        stmt = (
            select(Document)
            .where(Document.id == document_id)
            .with_for_update()
        )
        return await self.db.scalar(stmt)

    async def get_next_pending_step(self, document_id: int, current_order: int) -> Optional[DocumentWorkflowStep]:
        """Ищет следующий по порядку шаг в цепочке ожидания."""
        stmt = (
            select(DocumentWorkflowStep)
            .where(DocumentWorkflowStep.document_id == document_id)
            .where(DocumentWorkflowStep.step_order > current_order)
            .where(DocumentWorkflowStep.status == "PENDING")
            .order_by(DocumentWorkflowStep.step_order.asc())
        )
        # Использование db.scalar() извлечет первый элемент, 
        # но для защиты от избыточного трафика СУБД мы добавляем .limit(1) на уровне SQL
        return await self.db.scalar(stmt.limit(1))

    async def cancel_remaining_steps(self, document_id: int) -> None:
        """Отменяет все последующие шаги при отказе (REJECT)."""
        stmt = (
            update(DocumentWorkflowStep)
            .where(DocumentWorkflowStep.document_id == document_id)
            .where(DocumentWorkflowStep.status == "PENDING")
            .values(status="CANCELLED")
        )
        await self.db.execute(stmt)

    async def get_active_route_template(self, doc_type: str) -> Optional[RouteTemplate]:
        """Ищет активный шаблон маршрута админа для конкретного типа документа ERP."""
        stmt = (
            select(RouteTemplate)
            .where(RouteTemplate.document_type == doc_type)
            .where(RouteTemplate.is_active == True)
        )
        return await self.db.scalar(stmt)

    async def get_template_steps(self, template_id: int) -> Sequence[RouteStepTemplate]:
        """Извлекает все шаги шаблона, строго отсортированные по порядку."""
        stmt = (
            select(RouteStepTemplate)
            .where(RouteStepTemplate.template_id == template_id)
            .order_by(RouteStepTemplate.step_order.asc())
        )
        return (await self.db.scalars(stmt)).all()

    async def get_pending_tasks_for_user(self, user_id: int, user_role: Any) -> Sequence[Document]:
        """
        ЯДРО ТАСК-ЦЕНТРА:
        1. Находит документы, где требуется действие текущего пользователя (по роли или ID).
        2. Показывает Автору документы, вернувшиеся к нему после финала или отказа.
        3. Защищено от префиксов класса 'UserRole.' в строках СУБД PostgreSQL.
        """
        role_str = user_role.value if hasattr(user_role, "value") else str(user_role)
        alternative_role_str = f"UserRole.{role_str}" if not role_str.startswith("UserRole.") else role_str
        
        stmt = (
            select(Document)
            .join(DocumentWorkflowStep, Document.id == DocumentWorkflowStep.document_id)
            .where(Document.status.in_(["ON_APPROVAL", "REJECTED", "SIGNED"]))
            .where(DocumentWorkflowStep.status == "ACTIVE")
            .where(
                or_(
                    DocumentWorkflowStep.assigned_user_id == user_id,
                    DocumentWorkflowStep.assigned_role == role_str,
                    DocumentWorkflowStep.assigned_role == alternative_role_str
                )
            )
            .options(
                joinedload(Document.creator),
                joinedload(Document.attachments)
            )
            .order_by(Document.id.desc())
        )
        # В v2.0 для отношений «один ко многим» (вложения), подгружаемых через join/options,
        # метод unique() вызывается у объекта результата сессии для исключения дубликатов строк
        res = await self.db.scalars(stmt)
        return res.unique().all()

    async def get_workflow_steps(self, doc_id: int) -> Sequence[DocumentWorkflowStep]:
        """Извлекает все шаги согласования документа, проактивно загружая авторов действий."""
        stmt = (
            select(DocumentWorkflowStep)
            .where(DocumentWorkflowStep.document_id == doc_id)
            .options(joinedload(DocumentWorkflowStep.action_by_user))
            .order_by(DocumentWorkflowStep.step_order.asc())
        )
        return (await self.db.scalars(stmt)).all()

    async def get_user_tasks_count(self, user_id: int, user_role: Any) -> int:
        """Подсчитывает количество открытых задач пользователя для сайдбара."""
        role_str = user_role.value if hasattr(user_role, "value") else str(user_role)
        alternative_role_str = f"UserRole.{role_str}" if not role_str.startswith("UserRole.") else role_str
        
        stmt = (
            select(func.count(DocumentWorkflowStep.id))
            .join(Document, Document.id == DocumentWorkflowStep.document_id)
            .where(Document.status == "ON_APPROVAL")
            .where(DocumentWorkflowStep.status == "ACTIVE")
            .where(
                or_(
                    DocumentWorkflowStep.assigned_user_id == user_id,
                    DocumentWorkflowStep.assigned_role == role_str,
                    DocumentWorkflowStep.assigned_role == alternative_role_str
                )
            )
        )
        return await self.db.scalar(stmt) or 0

    async def get_active_route_types(self) -> Sequence[str]:
        """Возвращает список типов документов, у которых есть активные маршруты."""
        stmt = select(RouteTemplate.document_type).where(RouteTemplate.is_active == True)
        return (await self.db.scalars(stmt)).all()

    async def get_document_steps_with_users(self, document_id: int) -> Sequence[DocumentWorkflowStep]:
        """Решение N+1: Выгружает шаги согласования вместе с ФИО участников."""
        stmt = (
            select(DocumentWorkflowStep)
            .where(DocumentWorkflowStep.document_id == document_id)
            .options(joinedload(DocumentWorkflowStep.action_by_user))
            .order_by(DocumentWorkflowStep.step_order.asc())
        )
        return (await self.db.scalars(stmt)).all()

    async def is_document_waiting_author_review(self, doc_id: int, user_id: int) -> bool:
        """БИЗНЕС-ЛОГИКА ФИНАЛИЗАЦИИ СЭД."""
        # Использование db.get() проверяет внутреннюю память сессии перед запросом к БД
        document = await self.db.get(Document, doc_id)
        
        if not document:
            return False
            
        if document.status in ["REJECTED", "SIGNED"] and document.creator_id == user_id:
            return True
        return False

    async def get_document_by_id(self, document_id: int) -> Optional[Document]:
        """Извлекает документ из базы данных по его ID."""
        return await self.db.get(Document, document_id)

    async def move_document_to_archive(self, document: Document) -> None:
        """Переводит документ в архивный статус СУБД PostgreSQL 17."""
        document.status = "ARCHIVED"
        await self.db.flush()

    async def is_user_allowed_to_action_current_step(self, document_id: int, user_id: int, user_role: Any) -> bool:
        """Проверяет право текущего пользователя выполнить действие на активном этапе."""
        active_step = await self.get_active_step(document_id)
        if not active_step:
            return False

        role_str = user_role.value if hasattr(user_role, "value") else str(user_role)
        alternative_role_str = f"UserRole.{role_str}" if not role_str.startswith("UserRole.") else role_str

        if active_step.assigned_user_id and active_step.assigned_user_id == user_id:
            return True

        if active_step.assigned_role in [role_str, alternative_role_str]:
            return True

        return False