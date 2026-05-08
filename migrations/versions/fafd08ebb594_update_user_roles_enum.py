"""update_user_roles_enum

Revision ID: fafd08ebb594
Revises: adcda2ea85db
Create Date: 2026-05-07 16:52:49.954104

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fafd08ebb594'
down_revision: Union[str, Sequence[str], None] = 'adcda2ea85db'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    # ШАГ 1: Добавляем значения ВНЕ основной транзакции миграции
    # Используем autocommit, чтобы изменения сразу зафиксировались в БД
    with op.get_context().autocommit_block():
        for role in [
            'SUPER_ADMIN', 'CHIEF_ENGINEER', 'ACCOUNTANT', 
            'WAREHOUSE_KEEPER', 'SUPPLY_OFFICER', 'PTO_HEAD', 
            'PTO_ENGINEER', 'CLERK', 'PRODUCTION_MASTER'
        ]:
            # Используем чистый SQL для добавления значений
            op.execute(sa.text(f"ALTER TYPE userrole ADD VALUE IF NOT EXISTS '{role}'"))

    # ШАГ 2: Обновляем данные (теперь SUPER_ADMIN уже "зафиксирован" в типе данных)
    op.execute(sa.text("UPDATE employees SET role = 'SUPER_ADMIN' WHERE role = 'ADMIN'"))
    op.execute(sa.text("UPDATE employees SET role = 'CLERK' WHERE role = 'MANAGER'"))
    op.execute(sa.text("UPDATE employees SET role = 'PRODUCTION_MASTER' WHERE role = 'WORKER'"))

def downgrade():
    # При откате возвращаем значения к тем, что были раньше (если они еще в коде)
    op.execute(sa.text("UPDATE employees SET role = 'ADMIN' WHERE role = 'SUPER_ADMIN'"))