from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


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


class Detection(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    class_id: int = Field(ge=0)
    class_name: str = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0, le=1)
    bbox_xyxy: tuple[float, float, float, float]


class VisionPrediction(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    model_version: str = Field(min_length=1, max_length=100)
    image_width: int = Field(gt=0)
    image_height: int = Field(gt=0)
    detections: list[Detection]


class ClassificationInferenceResponse(BaseModel):
    event_id: UUID
    machine_id: str
    prediction: VisionPrediction
