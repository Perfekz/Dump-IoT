"""add rewards and classification event history

Revision ID: 20261128_0002
Revises: 20261121_0001
Create Date: 2026-11-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261128_0002"
down_revision: Union[str, Sequence[str], None] = "20261121_0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_usuarios_puntos_disponibles",
        "usuarios",
        "puntos_canjeados <= puntos_acumulados",
    )
    op.create_table(
        "premios",
        sa.Column("id_premio", sa.Integer(), nullable=False),
        sa.Column("nombre_premio", sa.String(length=120), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=False),
        sa.Column("puntos_requeridos", sa.Integer(), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column(
            "fecha_creacion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "puntos_requeridos > 0",
            name="ck_premios_puntos_requeridos",
        ),
        sa.PrimaryKeyConstraint("id_premio"),
        sa.UniqueConstraint("nombre_premio"),
    )
    op.create_table(
        "historial_recompensas",
        sa.Column("id_recompensa", sa.Integer(), nullable=False),
        sa.Column("id_usuario", sa.Integer(), nullable=False),
        sa.Column("id_premio", sa.Integer(), nullable=False),
        sa.Column("nombre_premio", sa.String(length=120), nullable=False),
        sa.Column("puntos_canjeados", sa.Integer(), nullable=False),
        sa.Column(
            "fecha_canje",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "puntos_canjeados > 0",
            name="ck_recompensas_puntos_canjeados",
        ),
        sa.ForeignKeyConstraint(["id_premio"], ["premios.id_premio"]),
        sa.ForeignKeyConstraint(["id_usuario"], ["usuarios.id_usuario"]),
        sa.PrimaryKeyConstraint("id_recompensa"),
    )
    op.create_index(
        "ix_historial_recompensas_id_usuario",
        "historial_recompensas",
        ["id_usuario"],
    )
    op.create_index(
        "ix_historial_recompensas_id_premio",
        "historial_recompensas",
        ["id_premio"],
    )
    op.create_index(
        "ix_historial_recompensas_fecha_canje",
        "historial_recompensas",
        ["fecha_canje"],
    )
    op.create_table(
        "eventos_clasificacion",
        sa.Column("event_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("machine_id", sa.String(length=64), nullable=False),
        sa.Column("weight_g", sa.Numeric(precision=10, scale=3), nullable=False),
        sa.Column("metal_detected", sa.Boolean(), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("anonymous_session_id", sa.Integer(), nullable=True),
        sa.Column("id_transaccion", sa.Integer(), nullable=True),
        sa.Column("request_sha256", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.String(length=100), nullable=False),
        sa.Column("prediction", sa.JSON(), nullable=False),
        sa.Column(
            "fecha_registro",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["anonymous_session_id"],
            ["sesiones_anonimas.id_sesion_anonima"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["id_transaccion"],
            ["historial_reciclaje.id_transaccion"],
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("event_id"),
    )
    op.create_index("ix_eventos_clasificacion_machine_id", "eventos_clasificacion", ["machine_id"])
    op.create_index(
        "ix_eventos_clasificacion_anonymous_session_id",
        "eventos_clasificacion",
        ["anonymous_session_id"],
    )
    op.create_index(
        "ix_eventos_clasificacion_id_transaccion",
        "eventos_clasificacion",
        ["id_transaccion"],
    )
    op.create_index(
        "ix_eventos_clasificacion_fecha_registro",
        "eventos_clasificacion",
        ["fecha_registro"],
    )


def downgrade() -> None:
    op.drop_index("ix_eventos_clasificacion_fecha_registro", table_name="eventos_clasificacion")
    op.drop_index("ix_eventos_clasificacion_id_transaccion", table_name="eventos_clasificacion")
    op.drop_index(
        "ix_eventos_clasificacion_anonymous_session_id",
        table_name="eventos_clasificacion",
    )
    op.drop_index("ix_eventos_clasificacion_machine_id", table_name="eventos_clasificacion")
    op.drop_table("eventos_clasificacion")
    op.drop_index("ix_historial_recompensas_fecha_canje", table_name="historial_recompensas")
    op.drop_index("ix_historial_recompensas_id_premio", table_name="historial_recompensas")
    op.drop_index(
        "ix_historial_recompensas_id_usuario",
        table_name="historial_recompensas",
    )
    op.drop_table("historial_recompensas")
    op.drop_table("premios")
    op.drop_constraint("ck_usuarios_puntos_disponibles", "usuarios", type_="check")
