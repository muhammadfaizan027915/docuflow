"""add message steps

Revision ID: a3f1c7d2e9b4
Revises: dd0cc711a6d6
Create Date: 2026-12-30 19:40:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a3f1c7d2e9b4'
down_revision: Union[str, Sequence[str], None] = 'dd0cc711a6d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('messages', sa.Column('steps', sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('messages', 'steps')
