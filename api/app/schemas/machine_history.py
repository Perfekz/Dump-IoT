from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.classification import AcceptanceDecision, VisionPrediction


class MachineHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: UUID
    machine_id: str
    weight_g: Decimal
    metal_detected: bool
    captured_at: datetime
    anonymous_session_id: int | None
    id_transaccion: int | None
    model_version: str
    prediction: VisionPrediction
    decision: AcceptanceDecision | None
    fecha_registro: datetime
