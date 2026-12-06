"""record individually rotated demo credentials

Revision ID: b731f0d2a8c4
Revises: 7c2f4b1a9d30
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b731f0d2a8c4"
down_revision: Union[str, None] = "7c2f4b1a9d30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_rotated_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "password_rotated_at")
