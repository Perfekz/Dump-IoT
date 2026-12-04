"""store ESP32 chamber availability reports on machine sessions

Revision ID: 20261204_0006
Revises: 20261203_0005
Create Date: 2026-12-04

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261204_0006"
down_revision: Union[str, Sequence[str], None] = "20261203_0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sesiones_maquina",
        sa.Column(
            "estado_camara",
            sa.String(length=16),
            server_default="UNKNOWN",
            nullable=False,
        ),
    )
    op.add_column(
        "sesiones_maquina",
        sa.Column("fecha_estado_camara", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_check_constraint(
        "ck_sesiones_maquina_estado_camara",
        "sesiones_maquina",
        "estado_camara IN ('UNKNOWN', 'EMPTY', 'OCCUPIED')",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_sesiones_maquina_estado_camara",
        "sesiones_maquina",
        type_="check",
    )
    op.drop_column("sesiones_maquina", "fecha_estado_camara")
    op.drop_column("sesiones_maquina", "estado_camara")
