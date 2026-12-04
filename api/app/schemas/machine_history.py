from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.classification import AcceptanceDecision, VisionPrediction


class ClassificationCorrectionRequest(BaseModel):
    material_corregido: str = Field(
        pattern=r"^(BOTELLA_PLASTICA|CARTON|LATA|VIDRIO)$"
    )
    motivo: str = Field(min_length=8, max_length=500)

    @field_validator("motivo")
    @classmethod
    def reason_must_not_be_whitespace(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 8:
            raise ValueError("El motivo debe tener al menos 8 caracteres.")
        return normalized


class ClassificationCorrectionResponse(BaseModel):
    id_correccion: int
    id_admin: int
    material_corregido: str
    motivo: str
    decision: AcceptanceDecision
    fecha_registro: datetime


class MachineHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: UUID
    machine_id: str
    weight_g: Decimal
    metal_detected: bool
    captured_at: datetime
    anonymous_session_id: int | None
    id_sesion_maquina: UUID | None
    id_transaccion: int | None
    model_version: str
    prediction: VisionPrediction
    decision: AcceptanceDecision | None
    effective_decision: AcceptanceDecision | None
    material_confirmado: str | None
    id_usuario_revision: int | None
    fecha_revision: datetime | None
    corrections: list[ClassificationCorrectionResponse] = Field(default_factory=list)
    fecha_registro: datetime
