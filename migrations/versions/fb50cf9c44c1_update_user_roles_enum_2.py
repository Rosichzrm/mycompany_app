"""update_user_roles_enum 2

Revision ID: fb50cf9c44c1
Revises: fafd08ebb594
Create Date: 2026-05-07 17:30:17.997700

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'fb50cf9c44c1'
down_revision: Union[str, Sequence[str], None] = 'fafd08ebb594'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    # 1. Создаем новый тип ENUM
    new_type = sa.Enum(
        'SUPER_ADMIN', 'CHIEF_ENGINEER', 'ACCOUNTANT', 
        'WAREHOUSE_KEEPER', 'SUPPLY_OFFICER', 'PTO_HEAD', 
        'PTO_ENGINEER', 'CLERK', 'PRODUCTION_MASTER', 
        name='userrole_new'
    )
    new_type.create(op.get_bind())

    # 2. Сбрасываем старое значение по умолчанию (оно мешает смене типа)
    op.execute("ALTER TABLE employees ALTER COLUMN role DROP DEFAULT")

    # 3. Гарантируем, что в данных нет старых ролей (ADMIN/WORKER/MANAGER)
    op.execute("UPDATE employees SET role = 'SUPER_ADMIN' WHERE role::text = 'ADMIN'")
    op.execute("UPDATE employees SET role = 'CLERK' WHERE role::text = 'MANAGER'")
    op.execute("UPDATE employees SET role = 'PRODUCTION_MASTER' WHERE role::text = 'WORKER'")

    # 4. Меняем тип колонки на новый
    op.execute(
        "ALTER TABLE employees ALTER COLUMN role TYPE userrole_new "
        "USING role::text::userrole_new"
    )

    # 5. Устанавливаем новое значение по умолчанию (например, CLERK)
    op.execute("ALTER TABLE employees ALTER COLUMN role SET DEFAULT 'CLERK'::userrole_new")

    # 6. Удаляем старый тип и переименовываем новый
    op.execute("DROP TYPE userrole")
    op.execute("ALTER TYPE userrole_new RENAME TO userrole")

def downgrade():
    # При откате просто возвращаем VARCHAR, если это потребуется
    op.execute("ALTER TABLE employees ALTER COLUMN role DROP DEFAULT")
    op.execute("ALTER TABLE employees ALTER COLUMN role TYPE VARCHAR(50)")
    op.execute("DROP TYPE IF EXISTS userrole")
