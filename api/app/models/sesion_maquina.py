from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint
from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.sesion_anonima import SesionAnonima
    from app.models.usuario import Usuario


class SesionMaquina(Base):
    __tablename__ = "sesiones_maquina"
    __table_args__ = (
        CheckConstraint(
            "estado IN ('ACTIVE', 'FINISHED', 'EXPIRED')",
            name="ck_sesiones_maquina_estado",
        ),
        CheckConstraint(
            "estado_camara IN ('UNKNOWN', 'EMPTY', 'OCCUPIED')",
            name="ck_sesiones_maquina_estado_camara",
        ),
        CheckConstraint(
            "(id_usuario IS NULL) <> (id_sesion_anonima IS NULL)",
            name="ck_sesiones_maquina_owner",
        ),
        Index(
            "uq_sesiones_maquina_active_machine",
            "machine_id",
            unique=True,
            postgresql_where=text("estado = 'ACTIVE'"),
            sqlite_where=text("estado = 'ACTIVE'"),
        ),
        Index(
            "uq_sesiones_maquina_active_user",
            "id_usuario",
            unique=True,
            postgresql_where=text("estado = 'ACTIVE'"),
            sqlite_where=text("estado = 'ACTIVE'"),
        ),
        Index(
            "uq_sesiones_maquina_active_anonymous",
            "id_sesion_anonima",
            unique=True,
            postgresql_where=text("estado = 'ACTIVE'"),
            sqlite_where=text("estado = 'ACTIVE'"),
        ),
    )

    id_sesion_maquina: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid4,
    )
    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    id_usuario: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id_usuario", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    id_sesion_anonima: Mapped[int | None] = mapped_column(
        ForeignKey("sesiones_anonimas.id_sesion_anonima", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    fecha_inicio: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    fecha_expiracion: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fecha_fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estado: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    estado_camara: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="UNKNOWN",
        server_default="UNKNOWN",
    )
    fecha_estado_camara: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    id_usuario_cierre: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id_usuario", ondelete="SET NULL")
    )
    motivo_cierre: Mapped[str | None] = mapped_column(String(500))

    usuario: Mapped["Usuario | None"] = relationship(foreign_keys=[id_usuario])
    sesion_anonima: Mapped["SesionAnonima | None"] = relationship()
    usuario_cierre: Mapped["Usuario | None"] = relationship(foreign_keys=[id_usuario_cierre])
