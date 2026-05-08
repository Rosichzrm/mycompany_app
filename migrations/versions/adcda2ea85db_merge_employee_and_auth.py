"""merge_employee_and_auth

Revision ID: adcda2ea85db
Revises: 1206b87d3be7
Create Date: 2026-05-05 14:45:04.497463

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'adcda2ea85db'
down_revision: Union[str, Sequence[str], None] = '1206b87d3be7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade():
    # 1. Сначала создаем тип ENUM вручную
    # Имя 'userrole' должно совпадать с тем, что в ошибке
    user_role_enum = sa.Enum('ADMIN', 'MANAGER', 'WORKER', name='userrole')
    user_role_enum.create(op.get_bind(), checkfirst=True)

    # 2. Теперь добавляем колонки
    op.add_column('employees', sa.Column('username', sa.String(length=50), nullable=False))
    # Укажите nullable=True временно, если в таблице уже есть данные, 
    # либо задайте default
    op.add_column('employees', sa.Column('role', sa.Enum('ADMIN', 'MANAGER', 'WORKER', name='userrole'), nullable=False, server_default='WORKER'))
    op.add_column('employees', sa.Column('is_active', sa.Boolean(), nullable=False, server_default='true'))

    # Создаем индекс для username
    op.create_index(op.f('ix_employees_username'), 'employees', ['username'], unique=True)


def downgrade():
    # Удаляем индекс
    op.drop_index(op.f('ix_employees_username'), table_name='employees')
    
    # Удаляем колонки
    op.drop_column('employees', 'is_active')
    op.drop_column('employees', 'role')
    op.drop_column('employees', 'username')

    # Удаляем тип ENUM
    sa.Enum(name='userrole').drop(op.get_bind(), checkfirst=True)
