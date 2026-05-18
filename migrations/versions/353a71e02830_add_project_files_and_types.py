"""add_project_files_and_types

Revision ID: 353a71e02830
Revises: 8119602b6035
Create Date: 2026-05-13 18:38:44.440573

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector


# revision identifiers, used by Alembic.
revision: str = '353a71e02830'
down_revision: Union[str, Sequence[str], None] = '8119602b6035'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Получаем текущее соединение с БД и проверяем существующие колонки
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    existing_columns = [col['name'] for col in inspector.get_columns('projects')]

    # 1. РУЧНОЕ СОЗДАНИЕ ТИПОВ ENUM (База знаний: защита от ошибок PostgreSQL)
    projecttype_enum = sa.Enum('CONSTRUCTION', 'GENERAL_BUSINESS', 'SAFETY', name='projecttype')
    projecttype_enum.create(bind, checkfirst=True)
    
    filecategory_enum = sa.Enum(
        'OVERVIEW', 'CONTRACT', 'SUPPLY', 'REGULATIONS', 'ID', 'EXECUTION', 'SAFETY', 
        name='filecategory'
    )
    filecategory_enum.create(bind, checkfirst=True)

    # 2. БЕЗОПАСНАЯ МОДИФИКАЦИЯ ТАБЛИЦЫ PROJECTS
    # Добавляем колонки только в том случае, если их еще нет в базе данных
    if 'project_type' not in existing_columns:
        op.add_column('projects', sa.Column('project_type', projecttype_enum, server_default='CONSTRUCTION', nullable=False))
    
    if 'contract_number' not in existing_columns:
        op.add_column('projects', sa.Column('contract_number', sa.String(length=100), nullable=True))
    
    if 'contract_date' not in existing_columns:
        op.add_column('projects', sa.Column('contract_date', sa.Date(), nullable=True))
    
    if 'contract_price' not in existing_columns:
        op.add_column('projects', sa.Column('contract_price', sa.Float(), nullable=True))

    # Проверяем, существует ли уже таблица project_files (например, если её создал create_all)
    existing_tables = inspector.get_table_names()
    
    # 3. СОЗДАНИЕ ТАБЛИЦЫ PROJECT_FILES (если она не создана)
    if 'project_files' not in existing_tables:
        op.create_table(
            'project_files',
            sa.Column('id', sa.Integer(), nullable=False, primary_key=True),
            sa.Column('filename', sa.String(length=255), nullable=False),
            sa.Column('file_path', sa.String(length=500), nullable=False),
            sa.Column('file_size', sa.Integer(), nullable=True),
            sa.Column('category', filecategory_enum, server_default='OVERVIEW', nullable=False),
            sa.Column('project_id', sa.Integer(), nullable=False),
            sa.Column('created_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.Column('updated_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
            sa.ForeignKeyConstraint(['project_id'], ['projects.id'], ondelete='CASCADE')
        )

def downgrade() -> None:
    bind = op.get_bind()
    inspector = Inspector.from_engine(bind)
    existing_tables = inspector.get_table_names()
    existing_columns = [col['name'] for col in inspector.get_columns('projects')]

    if 'project_files' in existing_tables:
        op.drop_table('project_files')
    
    if 'contract_price' in existing_columns:
        op.drop_column('projects', 'contract_price')
    if 'contract_date' in existing_columns:
        op.drop_column('projects', 'contract_date')
    if 'contract_number' in existing_columns:
        op.drop_column('projects', 'contract_number')
    if 'project_type' in existing_columns:
        op.drop_column('projects', 'project_type')
    
    filecategory_enum = sa.Enum(name='filecategory')
    filecategory_enum.drop(bind, checkfirst=True)
    
    projecttype_enum = sa.Enum(name='projecttype')
    projecttype_enum.drop(bind, checkfirst=True)