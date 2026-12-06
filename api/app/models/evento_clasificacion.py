from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    JSON,
    Numeric,
    String,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.correccion_clasificacion import CorreccionClasificacion
    from app.models.historial_reciclaje import HistorialReciclaje
    from app.models.sesion_anonima import SesionAnonima
    from app.models.sesion_maquina import SesionMaquina
    from app.models.usuario import Usuario


class EventoClasificacion(Base):
    __tablename__ = "eventos_clasificacion"
    __table_args__ = (
        CheckConstraint(
            "("
            "(material_confirmado IS NULL AND decision_efectiva IS NULL "
            "AND id_usuario_revision IS NULL AND fecha_revision IS NULL) OR "
            "(material_confirmado IS NOT NULL AND decision_efectiva IS NOT NULL "
            "AND fecha_revision IS NOT NULL AND "
            "((id_usuario_revision IS NOT NULL AND anonymous_session_id IS NULL) OR "
            "(id_usuario_revision IS NULL AND anonymous_session_id IS NOT NULL)))"
            ")",
            name="ck_eventos_clasificacion_review_fields",
        ),
    )

    event_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    machine_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    weight_g: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    metal_detected: Mapped[bool] = mapped_column(nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    anonymous_session_id: Mapped[int | None] = mapped_column(
        ForeignKey("sesiones_anonimas.id_sesion_anonima", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    id_sesion_maquina: Mapped[UUID | None] = mapped_column(
        ForeignKey(
            "sesiones_maquina.id_sesion_maquina",
            ondelete="SET NULL",
            name="fk_eventos_clasificacion_sesion_maquina",
        ),
        nullable=True,
        index=True,
    )
    id_transaccion: Mapped[int | None] = mapped_column(
        ForeignKey("historial_reciclaje.id_transaccion", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    prediction: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    decision: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    material_confirmado: Mapped[str | None] = mapped_column(String(100))
    decision_efectiva: Mapped[dict[str, object] | None] = mapped_column(
        JSON(none_as_null=True)
    )
    id_usuario_revision: Mapped[int | None] = mapped_column(
        ForeignKey(
            "usuarios.id_usuario",
            ondelete="RESTRICT",
            name="fk_eventos_clasificacion_usuario_revision",
        )
    )
    fecha_revision: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )

    sesion_anonima: Mapped["SesionAnonima | None"] = relationship()
    sesion_maquina: Mapped["SesionMaquina | None"] = relationship()
    usuario_revision: Mapped["Usuario | None"] = relationship()
    transaccion: Mapped["HistorialReciclaje | None"] = relationship()
    correcciones: Mapped[list["CorreccionClasificacion"]] = relationship(
        back_populates="evento",
        order_by="CorreccionClasificacion.id_correccion",
        cascade="all, delete-orphan",
    )
