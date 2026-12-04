from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import require_admin
from app.models.evento_clasificacion import EventoClasificacion
from app.models.usuario import Usuario
from app.schemas.classification import AcceptanceDecision
from app.schemas.machine_history import (
    ClassificationCorrectionResponse,
    MachineHistoryResponse,
)
from app.services.classification_event_service import list_classification_events


router = APIRouter(prefix="/admin/machine-history", tags=["historial de máquina"])


def _to_response(event: EventoClasificacion) -> MachineHistoryResponse:
    corrections = [
        ClassificationCorrectionResponse(
            id_correccion=correction.id_correccion,
            id_admin=correction.id_admin,
            material_corregido=correction.material_corregido,
            motivo=correction.motivo,
            decision=AcceptanceDecision.model_validate(correction.decision),
            fecha_registro=correction.fecha_registro,
        )
        for correction in event.correcciones
    ]
    original_decision = (
        AcceptanceDecision.model_validate(event.decision)
        if event.decision is not None
        else None
    )
    if event.decision_efectiva is not None:
        effective_decision = AcceptanceDecision.model_validate(event.decision_efectiva)
    elif corrections:
        effective_decision = corrections[-1].decision
    else:
        effective_decision = original_decision
    return MachineHistoryResponse(
        event_id=event.event_id,
        machine_id=event.machine_id,
        weight_g=event.weight_g,
        metal_detected=event.metal_detected,
        captured_at=event.captured_at,
        anonymous_session_id=event.anonymous_session_id,
        id_sesion_maquina=event.id_sesion_maquina,
        id_transaccion=event.id_transaccion,
        model_version=event.model_version,
        prediction=event.prediction,
        decision=original_decision,
        effective_decision=effective_decision,
        material_confirmado=event.material_confirmado,
        id_usuario_revision=event.id_usuario_revision,
        fecha_revision=event.fecha_revision,
        corrections=corrections,
        fecha_registro=event.fecha_registro,
    )


@router.get(
    "",
    response_model=list[MachineHistoryResponse],
    summary="Consultar el historial de eventos de máquina",
)
def get_machine_history(
    machine_id: str | None = Query(default=None, min_length=1, max_length=64),
    start: datetime | None = Query(default=None, alias="desde"),
    end: datetime | None = Query(default=None, alias="hasta"),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[MachineHistoryResponse]:
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_DATE_RANGE", "message": "La fecha inicial supera la final."},
        )
    events = list_classification_events(
        db,
        machine_id=machine_id,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
    )
    return [_to_response(event) for event in events]
