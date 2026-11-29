from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.historial_recompensa import HistorialRecompensa


class Premio(Base):
    __tablename__ = "premios"
    __table_args__ = (
        CheckConstraint("puntos_requeridos > 0", name="ck_premios_puntos_requeridos"),
    )

    id_premio: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_premio: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    descripcion: Mapped[str] = mapped_column(Text, nullable=False)
    puntos_requeridos: Mapped[int] = mapped_column(Integer, nullable=False)
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    fecha_creacion: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    canjes: Mapped[list["HistorialRecompensa"]] = relationship(back_populates="premio")
