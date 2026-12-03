"""persist classification acceptance decisions

Revision ID: 20261203_0003
Revises: 20261128_0002
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261203_0003"
down_revision: Union[str, Sequence[str], None] = "20261128_0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "eventos_clasificacion",
        sa.Column("decision", sa.JSON(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("eventos_clasificacion", "decision")
