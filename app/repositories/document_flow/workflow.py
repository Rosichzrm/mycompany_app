# app\repositories\workflow.py
from typing import Tuple, Optional, Sequence
from sqlalchemy import select, update, delete
from sqlalchemy.ext.asyncio import AsyncSession

# Централизованный импорт моделей и перечислений из нашего нового доменного пакета
from app.models import RouteTemplate, RouteStepTemplate, UserRole

class WorkflowRepository:
    def __init__(self, db: AsyncSession):
        self.db = db
 
    async def get_all_templates(self) -> Sequence[RouteTemplate]:
        """Извлекает все зарегистрированные шаблоны маршрутов СЭД."""
        stmt = select(RouteTemplate).order_by(RouteTemplate.created_at.desc())
        # В v2.0 используем db.scalars() вместо ручной связки execute + scalars
        return (await self.db.scalars(stmt)).all()
 
    async def create_template_with_steps(
        self,
        name: str,
        doc_type: str,
        roles: list[str]
    ) -> Sequence[RouteTemplate]:
        """
        БИЗНЕС-ЛОГИКА ШАБЛОНИЗАЦИИ:
        Создает заголовок маршрута и упаковывает цепочку шагов.
        Автоматически деактивирует прошлые правила для этого типа документа!
        """
        # Перед созданием нового активного правила принудительно гасим все старые
        deactivate_stmt = (
            update(RouteTemplate)
            .where(RouteTemplate.document_type == doc_type, RouteTemplate.is_active == True)
            .values(is_active=False)
        )
        await self.db.execute(deactivate_stmt)
 
        # 1. Создаем головную запись правила
        new_template = RouteTemplate(name=name, document_type=doc_type, is_active=True)
        self.db.add(new_template)
        await self.db.flush()
 
        # 2. Формируем строгую последовательность этапов
        for idx, role_val in enumerate(roles):
            if not role_val:
                continue
            
            # ФИКС: Безопасно извлекаем строковое значение роли (.value), так как 
            # поле модели assigned_role ожидает VARCHAR, а не объект Enum класса Python
            role_enum_value = UserRole(role_val).value if hasattr(UserRole(role_val), "value") else str(role_val)
            
            step = RouteStepTemplate(
                template_id=new_template.id,
                step_order=idx + 1,
                assigned_role=role_enum_value,
                step_type="SIGN"
            )
            self.db.add(step)
 
        await self.db.flush()
 
        # 3. Возвращаем свежий список
        return await self.get_all_templates()
 
    async def update_template(self, template_id: int, name: str, doc_type: str) -> None:
        """Обновляет заголовок шаблона маршрута."""
        stmt = (
            update(RouteTemplate)
            .where(RouteTemplate.id == template_id)
            .values(name=name, document_type=doc_type)
        )
        await self.db.execute(stmt)
        await self.db.flush()
 
    async def delete_template(self, template_id: int) -> Sequence[RouteTemplate]:
        """
        Каскадно удаляет шаблон и все его зависимые этапы.
        Сначала чистим шаги, затем заголовок, убран commit.
        """
        # 1. СНАЧАЛА удаляем все связанные этапы из таблицы шагов
        delete_steps_stmt = delete(RouteStepTemplate).where(RouteStepTemplate.template_id == template_id)
        await self.db.execute(delete_steps_stmt)
 
        # 2. И ТОЛЬКО ТЕПЕРЬ удаляем сам головной шаблон
        delete_template_stmt = delete(RouteTemplate).where(RouteTemplate.id == template_id)
        await self.db.execute(delete_template_stmt)
 
        # 3. Делаем flush для проверки ограничений СУБД (транзакцию закроет роутер)
        await self.db.flush()
 
        # 4. Возвращаем свежий чистый список для HTMX
        return await self.get_all_templates()
 
    async def update_template_with_steps(
        self,
        template_id: int,
        name: str,
        doc_type: str,
        roles: list[str]
    ) -> Sequence[RouteTemplate]:
        """
        ПЕРЕСБОРКА ЦЕПОЧКИ МАРШРУТА (Атомарная транзакция):
        Обновляет заголовок, полностью зачищает старые шаги 
        и разворачивает новую последовательность ролей.
        """
        # 1. Обновляем заголовок правила
        stmt_tmpl = (
            update(RouteTemplate)
            .where(RouteTemplate.id == template_id)
            .values(name=name, document_type=doc_type)
        )
        await self.db.execute(stmt_tmpl)
 
        # 2. Каскадно удаляем все старые шаги этого шаблона из route_step_templates
        stmt_del_steps = delete(RouteStepTemplate).where(RouteStepTemplate.template_id == template_id)
        await self.db.execute(stmt_del_steps)
 
        # 3. Накатываем новые измененные шаги
        for idx, role_val in enumerate(roles):
            if not role_val:
                continue
            
            role_enum_value = UserRole(role_val).value if hasattr(UserRole(role_val), "value") else str(role_val)
            
            new_step = RouteStepTemplate(
                template_id=template_id,
                step_order=idx + 1,
                assigned_role=role_enum_value,  # Записываем чистый VARCHAR
                step_type="SIGN"
            )
            self.db.add(new_step)
 
        await self.db.flush()
 
        # Безопасно возвращаем свежий список через scalars
        return await self.get_all_templates()
 
    async def get_template_with_steps(self, template_id: int) -> Tuple[Optional[RouteTemplate], Sequence[RouteStepTemplate]]:
        """Извлекает заголовок шаблона и всю цепочку его шагов."""
        # Использование db.get() мгновенно проверяет локальный кэш памяти сессии приложения
        template = await self.db.get(RouteTemplate, template_id)
 
        if not template:
            return None, []
 
        stmt_steps = (
            select(RouteStepTemplate)
            .where(RouteStepTemplate.template_id == template_id)
            .order_by(RouteStepTemplate.step_order.asc())
        )
        current_steps = (await self.db.scalars(stmt_steps)).all()
 
        return template, current_steps