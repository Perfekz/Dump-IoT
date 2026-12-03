from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, JSON, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.historial_reciclaje import HistorialReciclaje
    from app.models.sesion_anonima import SesionAnonima


class EventoClasificacion(Base):
    __tablename__ = "eventos_clasificacion"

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
    id_transaccion: Mapped[int | None] = mapped_column(
        ForeignKey("historial_reciclaje.id_transaccion", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    request_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(100), nullable=False)
    prediction: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    decision: Mapped[dict[str, object] | None] = mapped_column(JSON, nullable=True)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )

    sesion_anonima: Mapped["SesionAnonima | None"] = relationship()
    transaccion: Mapped["HistorialReciclaje | None"] = relationship()
