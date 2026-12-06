from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.historial_reciclaje import HistorialReciclaje


class SesionAnonima(Base):
    __tablename__ = "sesiones_anonimas"

    id_sesion_anonima: Mapped[int] = mapped_column(Integer, primary_key=True)
    fecha_inicio: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    access_token_hash: Mapped[str | None] = mapped_column(
        String(64),
        nullable=True,
        unique=True,
        index=True,
    )

    historial_reciclaje: Mapped[list["HistorialReciclaje"]] = relationship(
        back_populates="sesion_anonima"
    )
