from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_usuario: int
    nombre: str
    correo: EmailStr
    rol: str
    puntos_acumulados: int
    puntos_canjeados: int
    fecha_registro: datetime

    @computed_field
    @property
    def puntos_disponibles(self) -> int:
        return self.puntos_acumulados - self.puntos_canjeados


class UserProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    correo: EmailStr | None = None
