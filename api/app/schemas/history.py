from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class RecyclingHistoryDetailResponse(BaseModel):
    id_categoria: int
    nombre_categoria: str
    cantidad_categoria: int
    peso_promedio_categoria: Decimal | None
    puntos_generados: int


class RecyclingHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_transaccion: int
    id_usuario: int | None
    id_sesion_anonima: int | None
    fecha_transaccion: datetime
    puntos_totales: int
    detalles: list[RecyclingHistoryDetailResponse]
