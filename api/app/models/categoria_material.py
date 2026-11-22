from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.detalle_transaccion import DetalleTransaccion


class CategoriaMaterial(Base):
    __tablename__ = "categorias_material"
    __table_args__ = (
        CheckConstraint(
            "peso_minimo IS NULL OR peso_maximo IS NULL OR peso_minimo <= peso_maximo",
            name="ck_categorias_material_peso",
        ),
        CheckConstraint("puntos_otorgados >= 0", name="ck_categorias_material_puntos"),
    )

    id_categoria: Mapped[int] = mapped_column(Integer, primary_key=True)
    nombre_categoria: Mapped[str] = mapped_column(String(50), nullable=False, unique=True)
    peso_minimo: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    peso_maximo: Mapped[Decimal | None] = mapped_column(Numeric(10, 3), nullable=True)
    puntos_otorgados: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    detalle_transacciones: Mapped[list["DetalleTransaccion"]] = relationship(
        back_populates="categoria"
    )
