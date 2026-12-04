"""associate reviewed classifications with their machine session

Revision ID: 20261203_0005
Revises: 20261203_0004
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261203_0005"
down_revision: Union[str, Sequence[str], None] = "20261203_0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "eventos_clasificacion",
        sa.Column("id_sesion_maquina", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "eventos_clasificacion",
        sa.Column("material_confirmado", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "eventos_clasificacion",
        sa.Column("decision_efectiva", sa.JSON(), nullable=True),
    )
    op.add_column(
        "eventos_clasificacion",
        sa.Column("id_usuario_revision", sa.Integer(), nullable=True),
    )
    op.add_column(
        "eventos_clasificacion",
        sa.Column("fecha_revision", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_eventos_clasificacion_sesion_maquina",
        "eventos_clasificacion",
        "sesiones_maquina",
        ["id_sesion_maquina"],
        ["id_sesion_maquina"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_eventos_clasificacion_usuario_revision",
        "eventos_clasificacion",
        "usuarios",
        ["id_usuario_revision"],
        ["id_usuario"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(
        "ck_eventos_clasificacion_review_fields",
        "eventos_clasificacion",
        "("
        "(material_confirmado IS NULL AND decision_efectiva IS NULL "
        "AND id_usuario_revision IS NULL AND fecha_revision IS NULL) OR "
        "(material_confirmado IS NOT NULL AND decision_efectiva IS NOT NULL "
        "AND id_usuario_revision IS NOT NULL AND fecha_revision IS NOT NULL)"
        ")",
    )
    op.create_index(
        "ix_eventos_clasificacion_id_sesion_maquina",
        "eventos_clasificacion",
        ["id_sesion_maquina"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_eventos_clasificacion_id_sesion_maquina",
        table_name="eventos_clasificacion",
    )
    op.drop_constraint(
        "ck_eventos_clasificacion_review_fields",
        "eventos_clasificacion",
        type_="check",
    )
    op.drop_constraint(
        "fk_eventos_clasificacion_usuario_revision",
        "eventos_clasificacion",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_eventos_clasificacion_sesion_maquina",
        "eventos_clasificacion",
        type_="foreignkey",
    )
    op.drop_column("eventos_clasificacion", "fecha_revision")
    op.drop_column("eventos_clasificacion", "id_usuario_revision")
    op.drop_column("eventos_clasificacion", "decision_efectiva")
    op.drop_column("eventos_clasificacion", "material_confirmado")
    op.drop_column("eventos_clasificacion", "id_sesion_maquina")
