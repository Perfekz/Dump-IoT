from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_categoria: int
    nombre_categoria: str
    peso_minimo: Decimal | None
    peso_maximo: Decimal | None
    puntos_otorgados: int


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre_categoria: str = Field(min_length=1, max_length=50)
    peso_minimo: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    peso_maximo: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    puntos_otorgados: int = Field(ge=0)


class CategoryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre_categoria: str | None = Field(default=None, min_length=1, max_length=50)
    peso_minimo: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    peso_maximo: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=3)
    puntos_otorgados: int | None = Field(default=None, ge=0)
