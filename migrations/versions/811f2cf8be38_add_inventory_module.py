"""add_inventory_module

Revision ID: 811f2cf8be38
Revises: c664cadda21f
Create Date: 2026-05-27 11:44:53.678570

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '811f2cf8be38'
down_revision: Union[str, Sequence[str], None] = 'c664cadda21f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
