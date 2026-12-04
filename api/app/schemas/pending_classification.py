from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app.schemas.classification import (
    AcceptanceDecision,
    ClassificationInferenceResponse,
    VisionPrediction,
)


MaterialName = Literal["BOTELLA_PLASTICA", "CARTON", "LATA", "VIDRIO"]


class PendingClassificationCreated(BaseModel):
    pending_id: UUID
    machine_session_id: UUID
    event_id: UUID
    machine_id: str
    expires_at: datetime
    prediction: VisionPrediction


class PendingObjectReviewResponse(BaseModel):
    pending_id: UUID
    machine_session_id: UUID
    event_id: UUID
    machine_id: str
    captured_at: datetime
    weight_g: Decimal
    metal_detected: bool
    prediction: VisionPrediction
    original_decision: AcceptanceDecision
    expires_at: datetime
    status: Literal["PENDING", "PROCESSING", "COMPLETED"]
    material_confirmado: MaterialName | None = None
    decision_efectiva: AcceptanceDecision | None = None


class PendingObjectReviewRequest(BaseModel):
    material_confirmado: MaterialName


class PendingMachineResultResponse(BaseModel):
    pending_id: UUID
    status: Literal["PENDING", "COMPLETED"]
    expires_at: datetime
    result: ClassificationInferenceResponse | None = None


class PendingObjectReviewResult(BaseModel):
    pending_id: UUID
    event_id: UUID
    prediction: VisionPrediction
    decision_original: AcceptanceDecision
    material_confirmado: MaterialName
    decision_efectiva: AcceptanceDecision

