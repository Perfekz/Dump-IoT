"""support anonymous QR machine sessions

Revision ID: 20261205_0008
Revises: 20261204_0007
Create Date: 2026-12-05

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261205_0008"
down_revision: Union[str, Sequence[str], None] = "20261204_0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "sesiones_anonimas",
        sa.Column("access_token_hash", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_sesiones_anonimas_access_token_hash",
        "sesiones_anonimas",
        ["access_token_hash"],
        unique=True,
    )
    with op.batch_alter_table("sesiones_maquina") as batch_op:
        batch_op.alter_column(
            "id_usuario",
            existing_type=sa.Integer(),
            nullable=True,
        )
        batch_op.add_column(sa.Column("id_sesion_anonima", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_sesiones_maquina_sesion_anonima",
            "sesiones_anonimas",
            ["id_sesion_anonima"],
            ["id_sesion_anonima"],
            ondelete="RESTRICT",
        )
        batch_op.create_check_constraint(
            "ck_sesiones_maquina_owner",
            "(id_usuario IS NULL) <> (id_sesion_anonima IS NULL)",
        )
        batch_op.create_index("ix_sesiones_maquina_id_sesion_anonima", ["id_sesion_anonima"])
        batch_op.create_index(
            "uq_sesiones_maquina_active_anonymous",
            ["id_sesion_anonima"],
            unique=True,
            postgresql_where=sa.text("estado = 'ACTIVE'"),
            sqlite_where=sa.text("estado = 'ACTIVE'"),
        )
    with op.batch_alter_table("eventos_clasificacion") as batch_op:
        batch_op.drop_constraint(
            "ck_eventos_clasificacion_review_fields",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_eventos_clasificacion_review_fields",
            "("
            "(material_confirmado IS NULL AND decision_efectiva IS NULL "
            "AND id_usuario_revision IS NULL AND fecha_revision IS NULL) OR "
            "(material_confirmado IS NOT NULL AND decision_efectiva IS NOT NULL "
            "AND fecha_revision IS NOT NULL AND "
            "((id_usuario_revision IS NOT NULL AND anonymous_session_id IS NULL) OR "
            "(id_usuario_revision IS NULL AND anonymous_session_id IS NOT NULL)))"
            ")",
        )


def downgrade() -> None:
    connection = op.get_bind()
    anonymous_machine_sessions = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM sesiones_maquina "
            "WHERE id_sesion_anonima IS NOT NULL"
        )
    ).scalar_one()
    if anonymous_machine_sessions:
        raise RuntimeError(
            "No se puede revertir mientras existan sesiones de máquina anónimas."
        )

    with op.batch_alter_table("sesiones_maquina") as batch_op:
        batch_op.drop_index("uq_sesiones_maquina_active_anonymous")
        batch_op.drop_index("ix_sesiones_maquina_id_sesion_anonima")
        batch_op.drop_constraint("ck_sesiones_maquina_owner", type_="check")
        batch_op.drop_constraint(
            "fk_sesiones_maquina_sesion_anonima",
            type_="foreignkey",
        )
        batch_op.drop_column("id_sesion_anonima")
        batch_op.alter_column(
            "id_usuario",
            existing_type=sa.Integer(),
            nullable=False,
        )
    with op.batch_alter_table("eventos_clasificacion") as batch_op:
        batch_op.drop_constraint(
            "ck_eventos_clasificacion_review_fields",
            type_="check",
        )
        batch_op.create_check_constraint(
            "ck_eventos_clasificacion_review_fields",
            "("
            "(material_confirmado IS NULL AND decision_efectiva IS NULL "
            "AND id_usuario_revision IS NULL AND fecha_revision IS NULL) OR "
            "(material_confirmado IS NOT NULL AND decision_efectiva IS NOT NULL "
            "AND id_usuario_revision IS NOT NULL AND fecha_revision IS NOT NULL)"
            ")",
        )
    op.drop_index("ix_sesiones_anonimas_access_token_hash", table_name="sesiones_anonimas")
    op.drop_column("sesiones_anonimas", "access_token_hash")
