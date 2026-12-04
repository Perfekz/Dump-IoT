from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Path,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.auth import get_current_user, require_admin
from app.models.usuario import Usuario
from app.routers.classifications import verify_machine_access
from app.schemas.machine_session import (
    CabinCameraDetection,
    MachineChamberImageResponse,
    MachineChamberStateUpdate,
    MachineSessionCreate,
    MachineSessionFinish,
    MachineSessionRelease,
    MachineSessionResponse,
    MachineRuntimeStatusResponse,
)
from app.services.classification_input import (
    MAX_IMAGE_BYTES,
    InvalidImageError,
    validate_image,
)
from app.services.recycling_service import RecyclingValidationError
from app.services.pending_classification_service import pending_classification_store
from app.services.machine_session_service import (
    MachineNotReadyError,
    MachineOccupiedError,
    MachineSessionNotFoundError,
    UserHasActiveMachineSessionError,
    chamber_empty_requires_camera,
    finish_machine_session,
    get_active_machine_session_for_machine,
    get_active_session_for_user,
    list_active_machine_sessions,
    report_machine_chamber_state,
    release_machine_session,
    start_machine_session,
)
from app.vision.cabin import (
    CabinDetectionUnavailableError,
    CabinImageError,
    UnavailableCabinDetector,
)
from app.vision.cabin.captures import save_calibration_capture


router = APIRouter(tags=["sesiones de máquina"])
MACHINE_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"


def get_cabin_detector(request: Request):
    detector = getattr(request.app.state, "cabin_detector", None)
    if detector is None:
        return UnavailableCabinDetector(
            "El detector de cabina no se inicializó en la API."
        )
    return detector


def _session_not_active() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "code": "MACHINE_SESSION_NOT_ACTIVE",
            "message": "No hay una sesión activa para esta máquina.",
        },
    )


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


@router.get(
    "/machines/{machine_id}/session-state",
    response_model=MachineRuntimeStatusResponse,
    summary="Consultar sesión y estado de cámara para el ESP32",
)
def get_machine_runtime_status(
    machine_id: str = Path(
        min_length=1,
        max_length=64,
        pattern=MACHINE_ID_PATTERN,
    ),
    _: None = Depends(verify_machine_access),
    db: Session = Depends(get_db),
) -> MachineRuntimeStatusResponse:
    session = get_active_machine_session_for_machine(db, machine_id=machine_id)
    if session is None:
        return MachineRuntimeStatusResponse(
            machine_id=machine_id,
            estado_sesion="IDLE",
            id_sesion_maquina=None,
            estado_camara=None,
            fecha_estado_camara=None,
        )
    return MachineRuntimeStatusResponse(
        machine_id=machine_id,
        estado_sesion="ACTIVE",
        id_sesion_maquina=session.id_sesion_maquina,
        estado_camara=session.estado_camara,
        fecha_estado_camara=session.fecha_estado_camara,
    )


@router.post(
    "/machines/{machine_id}/chamber-state",
    response_model=MachineRuntimeStatusResponse,
    summary="Reportar el estado vacío u ocupado de la cámara",
    description=(
        "Reporta el estado sin imagen. Con la configuración por defecto "
        "(`CHAMBER_EMPTY_REQUIRES_CAMERA=true`) solo admite `OCCUPIED`; "
        "`EMPTY` debe confirmarse con una foto en `/chamber-image`."
    ),
    responses={
        409: {
            "description": (
                "No hay sesión activa o se intentó reportar EMPTY sin "
                "confirmación de cámara."
            )
        },
    },
)
def post_machine_chamber_state(
    payload: MachineChamberStateUpdate,
    machine_id: str = Path(
        min_length=1,
        max_length=64,
        pattern=MACHINE_ID_PATTERN,
    ),
    _: None = Depends(verify_machine_access),
    db: Session = Depends(get_db),
) -> MachineRuntimeStatusResponse:
    if payload.estado_camara == "EMPTY" and chamber_empty_requires_camera():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CAMERA_CONFIRMATION_REQUIRED",
                "message": (
                    "La cabina vacía debe confirmarse con una imagen en "
                    f"/api/v1/machines/{machine_id}/chamber-image."
                ),
            },
        )
    session = report_machine_chamber_state(
        db,
        machine_id=machine_id,
        chamber_state=payload.estado_camara,
    )
    if session is None:
        raise _session_not_active()
    return MachineRuntimeStatusResponse(
        machine_id=machine_id,
        estado_sesion="ACTIVE",
        id_sesion_maquina=session.id_sesion_maquina,
        estado_camara=session.estado_camara,
        fecha_estado_camara=session.fecha_estado_camara,
    )


@router.post(
    "/machines/{machine_id}/chamber-image",
    response_model=MachineChamberImageResponse,
    summary="Verificar con la cámara si la cabina está vacía",
    description=(
        "El ESP32 envía una foto de la cabina y la lectura de sus sensores "
        "locales. La API compara la foto con las referencias de cabina vacía "
        "y registra `EMPTY` solo si la cámara y los sensores coinciden en que "
        "no hay objeto; en cualquier otro caso registra `OCCUPIED`. La imagen "
        "no se almacena salvo que `CABIN_CAPTURE_DIR` esté configurado para "
        "calibración."
    ),
    responses={
        401: {"description": "La clave de máquina falta o no es válida."},
        409: {"description": "No hay una sesión activa para esta máquina."},
        413: {"description": "La imagen supera el tamaño o las dimensiones máximas."},
        415: {"description": "La imagen no es válida o su formato no está admitido."},
        503: {"description": "El detector de cabina no está disponible."},
    },
)
async def post_machine_chamber_image(
    request: Request,
    machine_id: str = Path(
        min_length=1,
        max_length=64,
        pattern=MACHINE_ID_PATTERN,
    ),
    sensor_ocupado: bool = Form(
        ...,
        description=(
            "true si la celda de carga u otro sensor local detecta un objeto; "
            "false si los sensores indican cabina vacía."
        ),
    ),
    image: UploadFile = File(
        ...,
        description="Foto JPEG o PNG de la cabina tomada por la cámara de la máquina.",
    ),
    _: None = Depends(verify_machine_access),
    db: Session = Depends(get_db),
) -> MachineChamberImageResponse:
    image_content = await image.read(MAX_IMAGE_BYTES + 1)
    try:
        validated_image = validate_image(image_content, image.content_type)
    except InvalidImageError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    if get_active_machine_session_for_machine(db, machine_id=machine_id) is None:
        raise _session_not_active()

    detector = get_cabin_detector(request)
    try:
        detection = await run_in_threadpool(detector.detect, validated_image.content)
    except CabinDetectionUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "CABIN_DETECTION_UNAVAILABLE", "message": str(exc)},
        ) from exc
    except CabinImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={"code": "INVALID_IMAGE", "message": str(exc)},
        ) from exc

    await run_in_threadpool(
        save_calibration_capture,
        machine_id=machine_id,
        image_bytes=validated_image.content,
        media_type=validated_image.media_type,
        sensor_occupied=sensor_ocupado,
        result=detection,
    )

    chamber_state = (
        "OCCUPIED" if sensor_ocupado or detection.occupied else "EMPTY"
    )
    session = report_machine_chamber_state(
        db,
        machine_id=machine_id,
        chamber_state=chamber_state,
    )
    if session is None:
        raise _session_not_active()

    return MachineChamberImageResponse(
        machine_id=machine_id,
        estado_sesion="ACTIVE",
        id_sesion_maquina=session.id_sesion_maquina,
        estado_camara=session.estado_camara,
        fecha_estado_camara=session.fecha_estado_camara,
        sensor_ocupado=sensor_ocupado,
        deteccion_camara=CabinCameraDetection(
            estado=detection.chamber_state,
            porcentaje_cambio=detection.change_percent,
            umbral_porcentaje=detection.change_percent_threshold,
            referencia_mas_parecida=detection.closest_reference,
        ),
    )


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
    active_session = get_active_session_for_user(db, user_id=user.id_usuario)
    if active_session is not None and active_session.id_sesion_maquina == session_id:
        pending_object = pending_classification_store.get_for_user(
            user_id=user.id_usuario,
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
            detail={
                "code": "SESSION_REWARD_CONFIGURATION_ERROR",
                "message": str(exc),
            },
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
    except RecyclingValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "SESSION_REWARD_CONFIGURATION_ERROR",
                "message": str(exc),
            },
        ) from exc
