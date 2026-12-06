from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.anonymous import get_current_anonymous_session
from app.models.sesion_anonima import SesionAnonima
from app.schemas.machine_session import (
    AnonymousMachineSessionFinishResponse,
    AnonymousMachineSessionSummary,
    MachineSessionCreate,
    MachineSessionFinish,
    MachineSessionResponse,
)
from app.services.machine_session_service import (
    MachineNotReadyError,
    MachineOccupiedError,
    MachineSessionNotFoundError,
    UserHasActiveMachineSessionError,
    finish_anonymous_machine_session,
    get_active_session_for_anonymous_session,
    start_anonymous_machine_session,
)
from app.services.pending_classification_service import pending_classification_store
from app.services.recycling_service import RecyclingValidationError, summarize_anonymous_machine_session


router = APIRouter(
    prefix="/anonymous-sessions/{anonymous_session_id}/machine-sessions",
    tags=["sesiones anónimas de máquina"],
)


def _require_session_owner(
    anonymous_session_id: int,
    session: SesionAnonima,
) -> None:
    if session.id_sesion_anonima != anonymous_session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "ANONYMOUS_SESSION_FORBIDDEN",
                "message": "La sesión anónima no corresponde a esta solicitud.",
            },
        )


@router.get("/current", response_model=MachineSessionResponse | None)
def get_current_anonymous_machine_session(
    anonymous_session_id: int,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> MachineSessionResponse | None:
    _require_session_owner(anonymous_session_id, anonymous_session)
    return get_active_session_for_anonymous_session(
        db,
        anonymous_session_id=anonymous_session.id_sesion_anonima,
    )


@router.get("/current/summary", response_model=AnonymousMachineSessionSummary)
def get_anonymous_machine_session_summary(
    anonymous_session_id: int,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> AnonymousMachineSessionSummary:
    _require_session_owner(anonymous_session_id, anonymous_session)
    active_session = get_active_session_for_anonymous_session(
        db,
        anonymous_session_id=anonymous_session.id_sesion_anonima,
    )
    if active_session is None:
        return AnonymousMachineSessionSummary(
            botellas_plasticas=0,
            latas=0,
            objetos_invalidos=0,
            puntos_obtenidos=0,
        )
    try:
        summary = summarize_anonymous_machine_session(
            db,
            machine_session_id=active_session.id_sesion_maquina,
        )
    except RecyclingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SESSION_REWARD_CONFIGURATION_ERROR", "message": str(exc)},
        ) from exc
    return AnonymousMachineSessionSummary(**summary)


@router.post(
    "",
    response_model=MachineSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_anonymous_machine_session(
    payload: MachineSessionCreate,
    response: Response,
    anonymous_session_id: int,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> MachineSessionResponse:
    _require_session_owner(anonymous_session_id, anonymous_session)
    try:
        machine_session, created = start_anonymous_machine_session(
            db,
            anonymous_session_id=anonymous_session.id_sesion_anonima,
            machine_id=payload.machine_id,
        )
    except MachineOccupiedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "MACHINE_OCCUPIED", "message": str(exc)},
        ) from exc
    except UserHasActiveMachineSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "ANONYMOUS_SESSION_HAS_ACTIVE_MACHINE_SESSION", "message": str(exc)},
        ) from exc

    if not created:
        response.status_code = status.HTTP_200_OK
    return machine_session


@router.post(
    "/{session_id}/finish",
    response_model=AnonymousMachineSessionFinishResponse,
)
def post_finish_anonymous_machine_session(
    session_id: UUID,
    payload: MachineSessionFinish,
    anonymous_session_id: int,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> AnonymousMachineSessionFinishResponse:
    _require_session_owner(anonymous_session_id, anonymous_session)
    active_session = get_active_session_for_anonymous_session(
        db,
        anonymous_session_id=anonymous_session.id_sesion_anonima,
    )
    if active_session is not None and active_session.id_sesion_maquina == session_id:
        pending_object = pending_classification_store.get_for_anonymous_session(
            anonymous_session_id=anonymous_session.id_sesion_anonima,
            machine_session_id=session_id,
        )
        if pending_object is not None and pending_object.status != "COMPLETED":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "PENDING_OBJECT_REVIEW_REQUIRED",
                    "message": "Confirma o deja expirar la revisión pendiente antes de finalizar.",
                },
            )

    try:
        machine_session, summary = finish_anonymous_machine_session(
            db,
            session_id=session_id,
            anonymous_session_id=anonymous_session.id_sesion_anonima,
            reason=payload.motivo,
        )
    except MachineSessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MACHINE_SESSION_NOT_FOUND", "message": str(exc)},
        ) from exc
    except MachineNotReadyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "MACHINE_NOT_READY", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "MACHINE_SESSION_FORBIDDEN", "message": str(exc)},
        ) from exc
    except RecyclingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "SESSION_REWARD_CONFIGURATION_ERROR", "message": str(exc)},
        ) from exc

    return AnonymousMachineSessionFinishResponse(
        sesion=machine_session,
        resumen=AnonymousMachineSessionSummary(**summary),
    )
