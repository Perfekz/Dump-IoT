from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.historial_reciclaje import HistorialReciclaje
    from app.models.categoria_material import CategoriaMaterial


class DetalleTransaccion(Base):
    __tablename__ = "detalle_transaccion"
    __table_args__ = (
        CheckConstraint(
            "cantidad_categoria > 0",
            name="ck_detalle_cantidad_categoria",
        ),
        CheckConstraint(
            "peso_promedio_categoria IS NULL OR peso_promedio_categoria >= 0",
            name="ck_detalle_peso_promedio",
        ),
        CheckConstraint("puntos_generados >= 0", name="ck_detalle_puntos_generados"),
    )

    id_detalle: Mapped[int] = mapped_column(Integer, primary_key=True)
    id_transaccion: Mapped[int] = mapped_column(
        ForeignKey("historial_reciclaje.id_transaccion", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    id_categoria: Mapped[int] = mapped_column(
        ForeignKey("categorias_material.id_categoria"),
        nullable=False,
        index=True,
    )
    cantidad_categoria: Mapped[int] = mapped_column(Integer, nullable=False)
    peso_promedio_categoria: Mapped[Decimal | None] = mapped_column(
        Numeric(10, 3),
        nullable=True,
    )
    puntos_generados: Mapped[int] = mapped_column(Integer, nullable=False)

    transaccion: Mapped["HistorialReciclaje"] = relationship(back_populates="detalles")
    categoria: Mapped["CategoriaMaterial"] = relationship(
        back_populates="detalle_transacciones"
    )
