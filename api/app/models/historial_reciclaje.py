from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.usuario import Usuario
    from app.models.sesion_anonima import SesionAnonima
    from app.models.detalle_transaccion import DetalleTransaccion


class HistorialReciclaje(Base):
    __tablename__ = "historial_reciclaje"
    __table_args__ = (
        CheckConstraint(
            "(id_usuario IS NULL) <> (id_sesion_anonima IS NULL)",
            name="ck_historial_una_sola_sesion",
        ),
        CheckConstraint("puntos_totales >= 0", name="ck_historial_puntos_totales"),
    )

    id_transaccion: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_usuario: Mapped[int | None] = mapped_column(
        ForeignKey("usuarios.id_usuario"),
        nullable=True,
        index=True,
    )
    id_sesion_anonima: Mapped[int | None] = mapped_column(
        ForeignKey("sesiones_anonimas.id_sesion_anonima"),
        nullable=True,
        index=True,
    )
    puntos_totales: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fecha_transaccion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    usuario: Mapped["Usuario | None"] = relationship(back_populates="historial_reciclaje")
    sesion_anonima: Mapped["SesionAnonima | None"] = relationship(
        back_populates="historial_reciclaje"
    )
    detalles: Mapped[list["DetalleTransaccion"]] = relationship(
        back_populates="transaccion",
        cascade="all, delete-orphan",
    )
