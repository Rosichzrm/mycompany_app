"""add_projects_tasks_and_last_seen

Revision ID: 66e1c73ea148
Revises: fb50cf9c44c1
Create Date: 2026-05-13 07:44:41.129584

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '66e1c73ea148'
down_revision: Union[str, Sequence[str], None] = 'fb50cf9c44c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Создаем тип taskpriority в PostgreSQL, так как его еще нет
    task_priority_enum = sa.Enum('LOW', 'MEDIUM', 'HIGH', 'URGENT', name='taskpriority')
    task_priority_enum.create(op.get_bind(), checkfirst=True)

    # 2. Добавляем новые значения в уже существующий тип taskstatus
    # В PostgreSQL ALTER TYPE нельзя выполнить внутри транзакции DDL на старых версиях, 
    # поэтому используем команду с checkfirst или выполняем через op.execute
    op.execute("COMMIT") # Выходим из транзакции для изменения Enum
    try:
        op.execute("ALTER TYPE taskstatus ADD VALUE 'REVIEW'")
    except Exception:
        pass
    try:
        op.execute("ALTER TYPE taskstatus ADD VALUE 'CANCELED'")
    except Exception:
        pass

    # 3. Добавляем пропущенную колонку last_seen для сотрудников
    # op.add_column('employees', sa.Column('last_seen', sa.DateTime(), nullable=True))

    # 4. Выполняем остальные автосгенерированные команды
    op.drop_index('ix_departments_id', table_name='departments')
    op.drop_column('departments', 'updated_at')
    op.drop_column('departments', 'created_at')
    op.drop_index('ix_employees_id', table_name='employees')
    op.drop_column('employees', 'updated_at')
    op.drop_column('employees', 'created_at')
    
    op.add_column('projects', sa.Column('address', sa.String(length=500), nullable=True))
    op.add_column('projects', sa.Column('status', sa.String(), nullable=False, server_default='active'))
    op.drop_index('ix_projects_id', table_name='projects')
    
    op.add_column('tasks', sa.Column('priority', sa.Enum('LOW', 'MEDIUM', 'HIGH', 'URGENT', name='taskpriority'), nullable=False))
    op.add_column('tasks', sa.Column('deadline', sa.Date(), nullable=True))
    op.add_column('tasks', sa.Column('estimated_hours', sa.Float(), nullable=True))
    op.add_column('tasks', sa.Column('creator_id', sa.Integer(), nullable=False))
    
    op.alter_column('tasks', 'status',
               existing_type=postgresql.ENUM('TODO', 'IN_PROGRESS', 'DONE', name='taskstatus'),
               nullable=False)
    op.alter_column('tasks', 'project_id',
               existing_type=sa.INTEGER(),
               nullable=False)
    op.drop_index('ix_tasks_id', table_name='tasks')
    op.create_foreign_key(None, 'tasks', 'employees', ['creator_id'], ['id'])
    # ### end Alembic commands ###


def downgrade() -> None:
    op.drop_constraint(None, 'tasks', type_='foreignkey')
    op.create_index('ix_tasks_id', 'tasks', ['id'], unique=False)
    op.alter_column('tasks', 'project_id', existing_type=sa.INTEGER(), nullable=True)
    op.alter_column('tasks', 'status', existing_type=postgresql.ENUM('TODO', 'IN_PROGRESS', 'DONE', name='taskstatus'), nullable=True)
    
    op.drop_column('tasks', 'creator_id')
    op.drop_column('tasks', 'estimated_hours')
    op.drop_column('tasks', 'deadline')
    op.drop_column('tasks', 'priority')
    
    op.create_index('ix_projects_id', 'projects', ['id'], unique=False)
    op.drop_column('projects', 'status')
    op.drop_column('projects', 'address')
    
    # op.drop_column('employees', 'last_seen')
    
    op.add_column('employees', sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), autoincrement=False, nullable=True))
    op.add_column('employees', sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True))
    op.create_index('ix_employees_id', 'employees', ['id'], unique=False)
    
    op.add_column('departments', sa.Column('created_at', postgresql.TIMESTAMP(timezone=True), server_default=sa.text('now()'), autoincrement=False, nullable=True))
    op.add_column('departments', sa.Column('updated_at', postgresql.TIMESTAMP(timezone=True), autoincrement=False, nullable=True))
    op.create_index('ix_departments_id', 'departments', ['id'], unique=False)
    
    sa.Enum(name='taskpriority').drop(op.get_bind(), checkfirst=True)
    # ### end Alembic commands ###
