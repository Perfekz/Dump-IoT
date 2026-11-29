from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PrizeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre_premio: str = Field(min_length=1, max_length=120)
    descripcion: str = Field(min_length=1, max_length=4000)
    puntos_requeridos: int = Field(gt=0)


class PrizeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre_premio: str | None = Field(default=None, min_length=1, max_length=120)
    descripcion: str | None = Field(default=None, min_length=1, max_length=4000)
    puntos_requeridos: int | None = Field(default=None, gt=0)
    activo: bool | None = None


class PrizeResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_premio: int
    nombre_premio: str
    descripcion: str
    puntos_requeridos: int
    activo: bool
    fecha_creacion: datetime


class RewardHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_recompensa: int
    id_usuario: int
    id_premio: int
    nombre_premio: str
    puntos_canjeados: int
    fecha_canje: datetime
