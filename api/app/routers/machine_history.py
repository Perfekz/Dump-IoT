from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import require_admin
from app.models.evento_clasificacion import EventoClasificacion
from app.models.usuario import Usuario
from app.schemas.machine_history import MachineHistoryResponse
from app.services.classification_event_service import list_classification_events


router = APIRouter(prefix="/admin/machine-history", tags=["historial de máquina"])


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
) -> list[EventoClasificacion]:
    if start is not None and end is not None and start > end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_DATE_RANGE", "message": "La fecha inicial supera la final."},
        )
    return list_classification_events(
        db,
        machine_id=machine_id,
        start=start,
        end=end,
        limit=limit,
        offset=offset,
    )
