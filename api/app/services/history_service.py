from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.detalle_transaccion import DetalleTransaccion
from app.models.historial_reciclaje import HistorialReciclaje


def list_recycling_history(
    db: Session,
    *,
    user_id: int | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    category_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[HistorialReciclaje]:
    statement = (
        select(HistorialReciclaje)
        .options(
            selectinload(HistorialReciclaje.detalles).selectinload(
                DetalleTransaccion.categoria
            )
        )
        .order_by(HistorialReciclaje.fecha_transaccion.desc())
        .limit(limit)
        .offset(offset)
    )
    if user_id is not None:
        statement = statement.where(HistorialReciclaje.id_usuario == user_id)
    if start is not None:
        statement = statement.where(HistorialReciclaje.fecha_transaccion >= start)
    if end is not None:
        statement = statement.where(HistorialReciclaje.fecha_transaccion <= end)
    if category_id is not None:
        statement = statement.where(
            HistorialReciclaje.detalles.any(
                DetalleTransaccion.id_categoria == category_id
            )
        )
    return list(db.scalars(statement))
