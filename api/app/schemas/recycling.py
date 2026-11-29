from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class RecyclingDetailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_categoria: int = Field(gt=0)
    cantidad_categoria: int = Field(gt=0)
    peso_promedio_categoria: Decimal | None = Field(default=None, ge=0)


class RecyclingTransactionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id_usuario: int | None = Field(default=None, gt=0)
    id_sesion_anonima: int | None = Field(default=None, gt=0)
    detalles: list[RecyclingDetailInput] = Field(min_length=1)


class RecyclingDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_detalle: int
    id_categoria: int
    nombre_categoria: str
    cantidad_categoria: int
    peso_promedio_categoria: Decimal | None
    puntos_por_item: int
    puntos_generados: int


class RecyclingTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_transaccion: int
    id_usuario: int | None
    id_sesion_anonima: int | None
    puntos_totales: int
    puntos_acumulados: int | None
    detalles: list[RecyclingDetailResponse]
