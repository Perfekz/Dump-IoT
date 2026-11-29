from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.usuario import Usuario
    from app.models.premio import Premio


class HistorialRecompensa(Base):
    __tablename__ = "historial_recompensas"
    __table_args__ = (
        CheckConstraint("puntos_canjeados > 0", name="ck_recompensas_puntos_canjeados"),
    )

    id_recompensa: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_usuario: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id_usuario"),
        nullable=False,
        index=True,
    )
    id_premio: Mapped[int] = mapped_column(
        ForeignKey("premios.id_premio"),
        nullable=False,
        index=True,
    )
    nombre_premio: Mapped[str] = mapped_column(String(120), nullable=False)
    puntos_canjeados: Mapped[int] = mapped_column(Integer, nullable=False)
    fecha_canje: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        index=True,
    )

    usuario: Mapped["Usuario"] = relationship(back_populates="historial_recompensas")
    premio: Mapped["Premio"] = relationship(back_populates="canjes")
