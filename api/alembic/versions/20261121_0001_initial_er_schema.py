"""initial ER schema

Revision ID: 20261121_0001
Revises:
Create Date: 2026-11-21

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261121_0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "usuarios",
        sa.Column("id_usuario", sa.Integer(), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("correo", sa.String(length=255), nullable=False),
        sa.Column("contrasena_hash", sa.String(length=255), nullable=False),
        sa.Column("rol", sa.String(length=20), nullable=False, server_default="registrado"),
        sa.Column("puntos_acumulados", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("puntos_canjeados", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "fecha_registro",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("rol IN ('admin', 'registrado')", name="ck_usuarios_rol"),
        sa.CheckConstraint(
            "puntos_acumulados >= 0",
            name="ck_usuarios_puntos_acumulados",
        ),
        sa.CheckConstraint(
            "puntos_canjeados >= 0",
            name="ck_usuarios_puntos_canjeados",
        ),
        sa.PrimaryKeyConstraint("id_usuario"),
        sa.UniqueConstraint("correo"),
    )

    op.create_table(
        "sesiones_anonimas",
        sa.Column("id_sesion_anonima", sa.Integer(), nullable=False),
        sa.Column(
            "fecha_inicio",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id_sesion_anonima"),
    )

    op.create_table(
        "categorias_material",
        sa.Column("id_categoria", sa.Integer(), nullable=False),
        sa.Column("nombre_categoria", sa.String(length=50), nullable=False),
        sa.Column("peso_minimo", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("peso_maximo", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column(
            "puntos_otorgados",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.CheckConstraint(
            "peso_minimo IS NULL OR peso_maximo IS NULL OR peso_minimo <= peso_maximo",
            name="ck_categorias_material_peso",
        ),
        sa.CheckConstraint(
            "puntos_otorgados >= 0",
            name="ck_categorias_material_puntos",
        ),
        sa.PrimaryKeyConstraint("id_categoria"),
        sa.UniqueConstraint("nombre_categoria"),
    )

    op.create_table(
        "historial_reciclaje",
        sa.Column("id_transaccion", sa.Integer(), nullable=False),
        sa.Column("id_usuario", sa.Integer(), nullable=True),
        sa.Column("id_sesion_anonima", sa.Integer(), nullable=True),
        sa.Column("puntos_totales", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "fecha_transaccion",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(id_usuario IS NULL) <> (id_sesion_anonima IS NULL)",
            name="ck_historial_una_sola_sesion",
        ),
        sa.CheckConstraint(
            "puntos_totales >= 0",
            name="ck_historial_puntos_totales",
        ),
        sa.ForeignKeyConstraint(
            ["id_usuario"],
            ["usuarios.id_usuario"],
        ),
        sa.ForeignKeyConstraint(
            ["id_sesion_anonima"],
            ["sesiones_anonimas.id_sesion_anonima"],
        ),
        sa.PrimaryKeyConstraint("id_transaccion"),
    )
    op.create_index(
        "ix_historial_reciclaje_id_usuario",
        "historial_reciclaje",
        ["id_usuario"],
    )
    op.create_index(
        "ix_historial_reciclaje_id_sesion_anonima",
        "historial_reciclaje",
        ["id_sesion_anonima"],
    )

    op.create_table(
        "detalle_transaccion",
        sa.Column("id_detalle", sa.Integer(), nullable=False),
        sa.Column("id_transaccion", sa.Integer(), nullable=False),
        sa.Column("id_categoria", sa.Integer(), nullable=False),
        sa.Column("cantidad_categoria", sa.Integer(), nullable=False),
        sa.Column("peso_promedio_categoria", sa.Numeric(precision=10, scale=3), nullable=True),
        sa.Column("puntos_generados", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "cantidad_categoria > 0",
            name="ck_detalle_cantidad_categoria",
        ),
        sa.CheckConstraint(
            "peso_promedio_categoria IS NULL OR peso_promedio_categoria >= 0",
            name="ck_detalle_peso_promedio",
        ),
        sa.CheckConstraint(
            "puntos_generados >= 0",
            name="ck_detalle_puntos_generados",
        ),
        sa.ForeignKeyConstraint(
            ["id_transaccion"],
            ["historial_reciclaje.id_transaccion"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["id_categoria"],
            ["categorias_material.id_categoria"],
        ),
        sa.PrimaryKeyConstraint("id_detalle"),
    )
    op.create_index(
        "ix_detalle_transaccion_id_transaccion",
        "detalle_transaccion",
        ["id_transaccion"],
    )
    op.create_index(
        "ix_detalle_transaccion_id_categoria",
        "detalle_transaccion",
        ["id_categoria"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_detalle_transaccion_id_categoria",
        table_name="detalle_transaccion",
    )
    op.drop_index(
        "ix_detalle_transaccion_id_transaccion",
        table_name="detalle_transaccion",
    )
    op.drop_table("detalle_transaccion")
    op.drop_index(
        "ix_historial_reciclaje_id_sesion_anonima",
        table_name="historial_reciclaje",
    )
    op.drop_index(
        "ix_historial_reciclaje_id_usuario",
        table_name="historial_reciclaje",
    )
    op.drop_table("historial_reciclaje")
    op.drop_table("categorias_material")
    op.drop_table("sesiones_anonimas")
    op.drop_table("usuarios")
