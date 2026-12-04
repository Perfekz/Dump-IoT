"""add expiring machine sessions and audited class corrections

Revision ID: 20261203_0004
Revises: 20261203_0003
Create Date: 2026-12-03

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261203_0004"
down_revision: Union[str, Sequence[str], None] = "20261203_0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "sesiones_maquina",
        sa.Column("id_sesion_maquina", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("machine_id", sa.String(length=64), nullable=False),
        sa.Column("id_usuario", sa.Integer(), nullable=False),
        sa.Column(
            "fecha_inicio",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("fecha_expiracion", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fecha_fin", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estado", sa.String(length=16), nullable=False),
        sa.Column("id_usuario_cierre", sa.Integer(), nullable=True),
        sa.Column("motivo_cierre", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "estado IN ('ACTIVE', 'FINISHED', 'EXPIRED')",
            name="ck_sesiones_maquina_estado",
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario"],
            ["usuarios.id_usuario"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario_cierre"],
            ["usuarios.id_usuario"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id_sesion_maquina"),
    )
    op.create_index(
        "ix_sesiones_maquina_machine_id",
        "sesiones_maquina",
        ["machine_id"],
    )
    op.create_index(
        "ix_sesiones_maquina_id_usuario",
        "sesiones_maquina",
        ["id_usuario"],
    )
    op.create_index(
        "uq_sesiones_maquina_active_machine",
        "sesiones_maquina",
        ["machine_id"],
        unique=True,
        postgresql_where=sa.text("estado = 'ACTIVE'"),
    )
    op.create_index(
        "uq_sesiones_maquina_active_user",
        "sesiones_maquina",
        ["id_usuario"],
        unique=True,
        postgresql_where=sa.text("estado = 'ACTIVE'"),
    )

    op.create_table(
        "correcciones_clasificacion",
        sa.Column("id_correccion", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("id_admin", sa.Integer(), nullable=False),
        sa.Column("material_corregido", sa.String(length=100), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("decision", sa.JSON(), nullable=False),
        sa.Column(
            "fecha_registro",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["eventos_clasificacion.event_id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["id_admin"],
            ["usuarios.id_usuario"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id_correccion"),
    )
    op.create_index(
        "ix_correcciones_clasificacion_event_id",
        "correcciones_clasificacion",
        ["event_id"],
    )
    op.create_index(
        "ix_correcciones_clasificacion_id_admin",
        "correcciones_clasificacion",
        ["id_admin"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_correcciones_clasificacion_id_admin",
        table_name="correcciones_clasificacion",
    )
    op.drop_index(
        "ix_correcciones_clasificacion_event_id",
        table_name="correcciones_clasificacion",
    )
    op.drop_table("correcciones_clasificacion")
    op.drop_index(
        "uq_sesiones_maquina_active_user",
        table_name="sesiones_maquina",
    )
    op.drop_index(
        "uq_sesiones_maquina_active_machine",
        table_name="sesiones_maquina",
    )
    op.drop_index("ix_sesiones_maquina_id_usuario", table_name="sesiones_maquina")
    op.drop_index("ix_sesiones_maquina_machine_id", table_name="sesiones_maquina")
    op.drop_table("sesiones_maquina")
