from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class MachineSessionCreate(BaseModel):
    machine_id: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$",
    )


class MachineSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_sesion_maquina: UUID
    machine_id: str
    id_usuario: int | None
    id_sesion_anonima: int | None
    fecha_inicio: datetime
    fecha_expiracion: datetime
    fecha_fin: datetime | None
    estado: Literal["ACTIVE", "FINISHED", "EXPIRED"]
    estado_camara: Literal["UNKNOWN", "EMPTY", "OCCUPIED"]
    fecha_estado_camara: datetime | None
    id_usuario_cierre: int | None
    motivo_cierre: str | None


class MachineChamberStateUpdate(BaseModel):
    estado_camara: Literal["EMPTY", "OCCUPIED"]


class MachineRuntimeStatusResponse(BaseModel):
    machine_id: str
    estado_sesion: Literal["IDLE", "ACTIVE"]
    id_sesion_maquina: UUID | None
    estado_camara: Literal["UNKNOWN", "EMPTY", "OCCUPIED"] | None
    fecha_estado_camara: datetime | None


class CabinCameraDetection(BaseModel):
    estado: Literal["EMPTY", "OCCUPIED"]
    porcentaje_cambio: float
    umbral_porcentaje: float
    referencia_mas_parecida: str


class MachineChamberImageResponse(MachineRuntimeStatusResponse):
    sensor_ocupado: bool
    deteccion_camara: CabinCameraDetection


class MachineSessionFinish(BaseModel):
    motivo: str | None = Field(default=None, max_length=500)


class AnonymousMachineSessionSummary(BaseModel):
    botellas_plasticas: int
    latas: int
    objetos_invalidos: int
    puntos_obtenidos: int


class AnonymousMachineSessionFinishResponse(BaseModel):
    sesion: MachineSessionResponse
    resumen: AnonymousMachineSessionSummary


class MachineSessionRelease(BaseModel):
    motivo: str = Field(min_length=8, max_length=500)

    @field_validator("motivo")
    @classmethod
    def reason_must_not_be_whitespace(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 8:
            raise ValueError("El motivo debe tener al menos 8 caracteres.")
        return normalized
