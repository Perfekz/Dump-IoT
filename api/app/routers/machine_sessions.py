from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_admin
from app.models.usuario import Usuario
from app.schemas.machine_session import (
    MachineSessionCreate,
    MachineSessionFinish,
    MachineSessionRelease,
    MachineSessionResponse,
)
from app.services.machine_session_service import (
    MachineOccupiedError,
    MachineSessionNotFoundError,
    UserHasActiveMachineSessionError,
    finish_machine_session,
    get_active_session_for_user,
    list_active_machine_sessions,
    release_machine_session,
    start_machine_session,
)


router = APIRouter(tags=["sesiones de máquina"])


@router.get(
    "/machine-sessions/current",
    response_model=MachineSessionResponse | None,
    summary="Consultar mi sesión activa de máquina",
)
def get_current_machine_session(
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MachineSessionResponse | None:
    return get_active_session_for_user(db, user_id=user.id_usuario)


@router.post(
    "/machine-sessions",
    response_model=MachineSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Reservar una máquina identificada por QR",
)
def post_machine_session(
    payload: MachineSessionCreate,
    response: Response,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MachineSessionResponse:
    if user.rol != "registrado":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "CUSTOMER_REQUIRED", "message": "Inicia sesión con una cuenta de usuario."},
        )
    try:
        session, created = start_machine_session(
            db,
            user_id=user.id_usuario,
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
            detail={"code": "USER_HAS_ACTIVE_MACHINE_SESSION", "message": str(exc)},
        ) from exc

    if not created:
        response.status_code = status.HTTP_200_OK
    return session


@router.post(
    "/machine-sessions/{session_id}/finish",
    response_model=MachineSessionResponse,
    summary="Finalizar mi sesión de máquina",
)
def post_finish_machine_session(
    session_id: UUID,
    payload: MachineSessionFinish,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MachineSessionResponse:
    try:
        return finish_machine_session(
            db,
            session_id=session_id,
            actor_user_id=user.id_usuario,
            actor_is_admin=False,
            reason=payload.motivo,
        )
    except MachineSessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MACHINE_SESSION_NOT_FOUND", "message": str(exc)},
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "MACHINE_SESSION_FORBIDDEN", "message": str(exc)},
        ) from exc


@router.get(
    "/admin/machine-sessions",
    response_model=list[MachineSessionResponse],
    summary="Listar sesiones activas de máquinas",
)
def get_active_machine_sessions(
    _: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> list[MachineSessionResponse]:
    return list_active_machine_sessions(db)


@router.post(
    "/admin/machine-sessions/{session_id}/release",
    response_model=MachineSessionResponse,
    summary="Liberar manualmente una sesión activa",
)
def post_release_machine_session(
    session_id: UUID,
    payload: MachineSessionRelease,
    user: Usuario = Depends(require_admin),
    db: Session = Depends(get_db),
) -> MachineSessionResponse:
    try:
        return release_machine_session(
            db,
            session_id=session_id,
            admin_user_id=user.id_usuario,
            reason=payload.motivo.strip(),
        )
    except MachineSessionNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "MACHINE_SESSION_NOT_FOUND", "message": str(exc)},
        ) from exc
