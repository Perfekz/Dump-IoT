from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, Text, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.evento_clasificacion import EventoClasificacion
    from app.models.usuario import Usuario


class CorreccionClasificacion(Base):
    __tablename__ = "correcciones_clasificacion"

    id_correccion: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("eventos_clasificacion.event_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_admin: Mapped[int] = mapped_column(
        ForeignKey("usuarios.id_usuario", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    material_corregido: Mapped[str] = mapped_column(String(100), nullable=False)
    motivo: Mapped[str] = mapped_column(Text, nullable=False)
    decision: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    fecha_registro: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    evento: Mapped["EventoClasificacion"] = relationship(back_populates="correcciones")
    admin: Mapped["Usuario"] = relationship()
