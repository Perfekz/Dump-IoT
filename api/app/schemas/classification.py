from datetime import datetime
from decimal import Decimal
from enum import Enum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DecisionStatus(str, Enum):
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    INCONCLUSIVE = "INCONCLUSIVE"


class DecisionDestination(str, Enum):
    BOTELLA_PLASTICA = "BOTELLA_PLASTICA"
    LATA = "LATA"
    REJECT_BIN = "REJECT_BIN"


class DecisionReason(str, Enum):
    ACCEPTED = "ACCEPTED"
    CONFIDENCE_BELOW_MINIMUM = "CONFIDENCE_BELOW_MINIMUM"
    UNKNOWN_CLASS = "UNKNOWN_CLASS"
    WEIGHT_OUT_OF_RANGE = "WEIGHT_OUT_OF_RANGE"
    CLASS_WEIGHT_MISMATCH = "CLASS_WEIGHT_MISMATCH"
    MATERIAL_NOT_ACCEPTED = "MATERIAL_NOT_ACCEPTED"
    INDUCTIVE_MISMATCH = "INDUCTIVE_MISMATCH"
    INVALID_WEIGHT = "INVALID_WEIGHT"


class ClassificationMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: UUID
    machine_id: str = Field(min_length=1, max_length=64)
    weight_g: Decimal = Field(ge=0, max_digits=10, decimal_places=3)
    metal_detected: bool
    captured_at: datetime
    anonymous_session_id: int | None = Field(default=None, gt=0)

    @field_validator("machine_id")
    @classmethod
    def machine_id_must_not_be_whitespace(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("El identificador de la máquina no puede estar vacío.")
        return normalized

    @field_validator("captured_at")
    @classmethod
    def captured_at_must_include_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("La fecha de captura debe incluir una zona horaria.")
        return value


class VisionPrediction(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    model_version: str = Field(min_length=1, max_length=100)
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    class_id: int = Field(ge=0)
    class_name: str = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0, le=1)


class AcceptanceDecision(BaseModel):
    status: DecisionStatus
    reason_code: DecisionReason
    destination: DecisionDestination
    material: str | None


class ClassificationInferenceResponse(BaseModel):
    event_id: UUID
    machine_id: str
    prediction: VisionPrediction
    decision: AcceptanceDecision
