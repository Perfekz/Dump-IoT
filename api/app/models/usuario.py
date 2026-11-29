from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.historial_reciclaje import HistorialReciclaje
    from app.models.historial_recompensa import HistorialRecompensa


class Usuario(Base):
    __tablename__ = "usuarios"
    __table_args__ = (
        CheckConstraint("rol IN ('admin', 'registrado')", name="ck_usuarios_rol"),
        CheckConstraint("puntos_acumulados >= 0", name="ck_usuarios_puntos_acumulados"),
        CheckConstraint("puntos_canjeados >= 0", name="ck_usuarios_puntos_canjeados"),
        CheckConstraint(
            "puntos_canjeados <= puntos_acumulados",
            name="ck_usuarios_puntos_disponibles",
        ),
    )

    id_usuario: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    correo: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    contrasena_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    rol: Mapped[str] = mapped_column(String(20), nullable=False, default="registrado")
    puntos_acumulados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    puntos_canjeados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    historial_reciclaje: Mapped[list["HistorialReciclaje"]] = relationship(
        back_populates="usuario"
    )
    historial_recompensas: Mapped[list["HistorialRecompensa"]] = relationship(
        back_populates="usuario"
    )
