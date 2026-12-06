from datetime import datetime, timezone
from json import JSONDecodeError
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.concurrency import run_in_threadpool
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.dependencies.anonymous import get_current_anonymous_session
from app.dependencies.auth import get_current_user
from app.models.evento_clasificacion import EventoClasificacion
from app.models.sesion_anonima import SesionAnonima
from app.models.usuario import Usuario
from app.routers.classifications import get_vision_provider, verify_machine_access
from app.schemas.classification import (
    ClassificationInferenceResponse,
    ClassificationMetadata,
)
from app.schemas.pending_classification import (
    PendingClassificationCreated,
    PendingMachineResultResponse,
    PendingObjectReviewRequest,
    PendingObjectReviewResponse,
    PendingObjectReviewResult,
)
from app.vision.contracts import VisionProvider
from app.services.acceptance_service import decide_acceptance
from app.services.classification_event_service import (
    EventIdConflictError,
    persist_classification_event,
    request_fingerprint,
)
from app.services.classification_input import (
    MAX_IMAGE_BYTES,
    InvalidImageError,
    validate_image,
)
from app.services.machine_session_service import (
    get_active_machine_session,
    get_active_session_for_anonymous_session,
    get_active_session_for_user,
)
from app.services.pending_classification_service import (
    PendingObjectForbiddenError,
    PendingObjectNotFoundError,
    PendingQueueFullError,
    PendingReviewConflictError,
    PendingSessionBusyError,
    PendingClassification,
    pending_classification_store,
)
from app.validation_errors import translate_validation_errors
from app.vision.provider import (
    VisionInferenceError,
    VisionUnavailableError,
)


router = APIRouter(tags=["revisión temporal de objetos"])
CLASS_IDS = {
    "BOTELLA_PLASTICA": 0,
    "CARTON": 1,
    "LATA": 2,
    "VIDRIO": 3,
}


def _pending_review_response(
    item: PendingClassification,
) -> PendingObjectReviewResponse:
    return PendingObjectReviewResponse(
        pending_id=item.pending_id,
        machine_session_id=item.machine_session_id,
        event_id=item.metadata.event_id,
        machine_id=item.metadata.machine_id,
        captured_at=item.metadata.captured_at,
        weight_g=item.metadata.weight_g,
        metal_detected=item.metadata.metal_detected,
        prediction=item.prediction,
        original_decision=item.original_decision,
        expires_at=item.expires_at,
        status=item.status,
        material_confirmado=item.material_confirmado,
        decision_efectiva=item.decision_efectiva,
    )


@router.post(
    "/classifications/pending",
    response_model=PendingClassificationCreated,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Enviar un objeto para revisión temporal del usuario",
)
async def post_pending_classification(
    response: Response,
    machine_session_id: UUID = Form(...),
    metadata: str = Form(..., description="Metadatos de clasificación codificados como JSON."),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: None = Depends(verify_machine_access),
    vision_provider: VisionProvider = Depends(get_vision_provider),
) -> PendingClassificationCreated:
    try:
        parsed_metadata = ClassificationMetadata.model_validate_json(metadata)
    except JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_METADATA",
                "message": "Los metadatos enviados no son válidos.",
            },
        ) from exc
    except ValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_METADATA",
                "message": "Los metadatos enviados no son válidos.",
                "errors": translate_validation_errors(exc.errors()),
            },
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_METADATA",
                "message": "Los metadatos enviados no son válidos.",
            },
        ) from exc

    active_session = get_active_machine_session(
        db,
        session_id=machine_session_id,
        machine_id=parsed_metadata.machine_id,
    )
    if active_session is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "INVALID_MACHINE_SESSION",
                "message": "No hay una sesión QR activa para esta máquina.",
            },
        )
    if (
        parsed_metadata.anonymous_session_id is not None
        and parsed_metadata.anonymous_session_id != active_session.id_sesion_anonima
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "ANONYMOUS_SESSION_MISMATCH",
                "message": "La sesión anónima no corresponde a la sesión QR activa.",
            },
        )
    effective_metadata = parsed_metadata.model_copy(
        update={"anonymous_session_id": active_session.id_sesion_anonima}
    )
    image_content = await image.read(MAX_IMAGE_BYTES + 1)
    try:
        validated_image = validate_image(image_content, image.content_type)
    except InvalidImageError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc

    fingerprint = request_fingerprint(effective_metadata, validated_image.content)
    try:
        existing_pending = pending_classification_store.find_by_event(
            event_id=effective_metadata.event_id,
            machine_session_id=machine_session_id,
            user_id=active_session.id_usuario,
            anonymous_session_id=active_session.id_sesion_anonima,
            request_sha256=fingerprint,
        )
    except PendingReviewConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EVENT_ID_CONFLICT", "message": str(exc)},
        ) from exc
    if existing_pending is not None:
        response.status_code = status.HTTP_200_OK
        return PendingClassificationCreated(
            pending_id=existing_pending.pending_id,
            machine_session_id=existing_pending.machine_session_id,
            event_id=existing_pending.metadata.event_id,
            machine_id=existing_pending.metadata.machine_id,
            expires_at=existing_pending.expires_at,
            prediction=existing_pending.prediction,
        )
    if db.get(EventoClasificacion, effective_metadata.event_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "EVENT_ALREADY_CLASSIFIED",
                "message": "Este event_id ya fue procesado.",
            },
        )

    try:
        prediction = await run_in_threadpool(
            vision_provider.predict,
            validated_image.content,
        )
    except VisionUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "VISION_UNAVAILABLE", "message": str(exc)},
        ) from exc
    except VisionInferenceError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"code": "VISION_INFERENCE_FAILED", "message": str(exc)},
        ) from exc

    if prediction.image_width != validated_image.width or (
        prediction.image_height != validated_image.height
    ):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "code": "VISION_RESULT_IMAGE_MISMATCH",
                "message": "El proveedor devolvió dimensiones distintas a la imagen.",
            },
        )

    original_decision = decide_acceptance(
        prediction,
        weight_g=effective_metadata.weight_g,
        metal_detected=effective_metadata.metal_detected,
    )
    try:
        pending, created = pending_classification_store.create(
            machine_session_id=machine_session_id,
            user_id=active_session.id_usuario,
            anonymous_session_id=active_session.id_sesion_anonima,
            metadata=effective_metadata,
            image_bytes=validated_image.content,
            image_media_type=validated_image.media_type,
            prediction=prediction,
            original_decision=original_decision,
            request_sha256=fingerprint,
        )
    except PendingSessionBusyError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "OBJECT_REVIEW_PENDING", "message": str(exc)},
        ) from exc
    except PendingQueueFullError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "OBJECT_REVIEW_QUEUE_FULL", "message": str(exc)},
        ) from exc
    except PendingReviewConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EVENT_ID_CONFLICT", "message": str(exc)},
        ) from exc

    if not created:
        response.status_code = status.HTTP_200_OK
    return PendingClassificationCreated(
        pending_id=pending.pending_id,
        machine_session_id=pending.machine_session_id,
        event_id=pending.metadata.event_id,
        machine_id=pending.metadata.machine_id,
        expires_at=pending.expires_at,
        prediction=pending.prediction,
    )


@router.get(
    "/classifications/pending/{pending_id}",
    response_model=PendingMachineResultResponse,
    summary="Consultar el resultado de un objeto enviado para revisión",
)
def get_pending_machine_result(
    pending_id: UUID,
    machine_id: str = Query(min_length=1, max_length=64),
    _: None = Depends(verify_machine_access),
) -> PendingMachineResultResponse:
    try:
        item = pending_classification_store.get_for_machine(
            pending_id=pending_id,
            machine_id=machine_id,
        )
    except PendingObjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "PENDING_OBJECT_EXPIRED", "message": str(exc)},
        ) from exc
    except PendingObjectForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PENDING_OBJECT_FORBIDDEN", "message": str(exc)},
        ) from exc

    return PendingMachineResultResponse(
        pending_id=item.pending_id,
        status="COMPLETED" if item.machine_result is not None else "PENDING",
        expires_at=item.expires_at,
        result=item.machine_result,
    )


@router.get(
    "/machine-sessions/current/pending-object",
    response_model=PendingObjectReviewResponse | None,
    summary="Consultar el objeto pendiente de revisión de mi sesión",
)
def get_current_pending_object(
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PendingObjectReviewResponse | None:
    session = get_active_session_for_user(db, user_id=user.id_usuario)
    if session is None:
        return None
    item = pending_classification_store.get_for_user(
        user_id=user.id_usuario,
        machine_session_id=session.id_sesion_maquina,
    )
    return _pending_review_response(item) if item is not None else None


@router.get(
    "/anonymous-sessions/{anonymous_session_id}/machine-sessions/current/pending-object",
    response_model=PendingObjectReviewResponse | None,
)
def get_current_anonymous_pending_object(
    anonymous_session_id: int,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> PendingObjectReviewResponse | None:
    if anonymous_session.id_sesion_anonima != anonymous_session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ANONYMOUS_SESSION_FORBIDDEN", "message": "La sesión anónima no corresponde."},
        )
    session = get_active_session_for_anonymous_session(
        db,
        anonymous_session_id=anonymous_session_id,
    )
    if session is None:
        return None
    item = pending_classification_store.get_for_anonymous_session(
        anonymous_session_id=anonymous_session_id,
        machine_session_id=session.id_sesion_maquina,
    )
    return _pending_review_response(item) if item is not None else None


@router.get(
    "/machine-sessions/current/pending-object/{pending_id}/image",
    summary="Obtener la imagen temporal de un objeto pendiente",
)
def get_pending_object_image(
    pending_id: UUID,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    session = get_active_session_for_user(db, user_id=user.id_usuario)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MACHINE_SESSION_REQUIRED",
                "message": "No tienes una sesión de máquina activa.",
            },
        )
    try:
        item = pending_classification_store.get_image(
            pending_id=pending_id,
            user_id=user.id_usuario,
            machine_session_id=session.id_sesion_maquina,
        )
    except PendingObjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "PENDING_IMAGE_EXPIRED", "message": str(exc)},
        ) from exc
    except PendingObjectForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PENDING_OBJECT_FORBIDDEN", "message": str(exc)},
        ) from exc
    return Response(
        content=item.image_bytes,
        media_type=item.image_media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.get(
    "/anonymous-sessions/{anonymous_session_id}/machine-sessions/current/pending-object/{pending_id}/image",
    summary="Obtener la imagen de un objeto pendiente anónimo",
)
def get_anonymous_pending_object_image(
    anonymous_session_id: int,
    pending_id: UUID,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> Response:
    if anonymous_session.id_sesion_anonima != anonymous_session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ANONYMOUS_SESSION_FORBIDDEN", "message": "La sesión anónima no corresponde."},
        )
    session = get_active_session_for_anonymous_session(
        db,
        anonymous_session_id=anonymous_session_id,
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MACHINE_SESSION_REQUIRED",
                "message": "No hay una sesión de máquina anónima activa.",
            },
        )
    try:
        item = pending_classification_store.get_image(
            pending_id=pending_id,
            anonymous_session_id=anonymous_session_id,
            machine_session_id=session.id_sesion_maquina,
        )
    except PendingObjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "PENDING_IMAGE_EXPIRED", "message": str(exc)},
        ) from exc
    except PendingObjectForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PENDING_OBJECT_FORBIDDEN", "message": str(exc)},
        ) from exc
    return Response(
        content=item.image_bytes,
        media_type=item.image_media_type,
        headers={"Cache-Control": "no-store"},
    )


@router.post(
    "/machine-sessions/current/pending-object/{pending_id}/review",
    response_model=PendingObjectReviewResult,
    summary="Confirmar o corregir el material antes de responder a la máquina",
)
def review_current_pending_object(
    pending_id: UUID,
    payload: PendingObjectReviewRequest,
    user: Usuario = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PendingObjectReviewResult:
    if user.rol != "registrado":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "CUSTOMER_REQUIRED",
                "message": "Inicia sesión con una cuenta de usuario.",
            },
        )
    session = get_active_session_for_user(db, user_id=user.id_usuario)
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MACHINE_SESSION_REQUIRED",
                "message": "No tienes una sesión de máquina activa.",
            },
        )
    return _review_pending_classification(
        pending_id=pending_id,
        payload=payload,
        machine_session_id=session.id_sesion_maquina,
        user_id=user.id_usuario,
        anonymous_session_id=None,
        db=db,
    )


@router.post(
    "/anonymous-sessions/{anonymous_session_id}/machine-sessions/current/pending-object/{pending_id}/review",
    response_model=PendingObjectReviewResult,
)
def review_current_anonymous_pending_object(
    anonymous_session_id: int,
    pending_id: UUID,
    payload: PendingObjectReviewRequest,
    anonymous_session: SesionAnonima = Depends(get_current_anonymous_session),
    db: Session = Depends(get_db),
) -> PendingObjectReviewResult:
    if anonymous_session.id_sesion_anonima != anonymous_session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "ANONYMOUS_SESSION_FORBIDDEN", "message": "La sesión anónima no corresponde."},
        )
    session = get_active_session_for_anonymous_session(
        db,
        anonymous_session_id=anonymous_session_id,
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "MACHINE_SESSION_REQUIRED",
                "message": "No hay una sesión de máquina anónima activa.",
            },
        )
    return _review_pending_classification(
        pending_id=pending_id,
        payload=payload,
        machine_session_id=session.id_sesion_maquina,
        user_id=None,
        anonymous_session_id=anonymous_session_id,
        db=db,
    )


def _review_pending_classification(
    *,
    pending_id: UUID,
    payload: PendingObjectReviewRequest,
    machine_session_id: UUID,
    user_id: int | None,
    anonymous_session_id: int | None,
    db: Session,
) -> PendingObjectReviewResult:
    try:
        item, claimed = pending_classification_store.claim_review(
            pending_id=pending_id,
            user_id=user_id,
            anonymous_session_id=anonymous_session_id,
            machine_session_id=machine_session_id,
            material=payload.material_confirmado,
        )
    except PendingObjectNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail={"code": "PENDING_OBJECT_EXPIRED", "message": str(exc)},
        ) from exc
    except PendingObjectForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "PENDING_OBJECT_FORBIDDEN", "message": str(exc)},
        ) from exc
    except PendingReviewConflictError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "PENDING_REVIEW_CONFLICT", "message": str(exc)},
        ) from exc

    if not claimed:
        return _review_result(item)

    original_prediction = item.prediction
    confirmed_prediction = original_prediction.model_copy(
        update={
            "class_id": CLASS_IDS[payload.material_confirmado],
            "class_name": payload.material_confirmado,
            "confidence": 1.0,
        }
    )
    effective_decision = decide_acceptance(
        confirmed_prediction,
        weight_g=item.metadata.weight_g,
        metal_detected=item.metadata.metal_detected,
    )
    try:
        persist_classification_event(
            db,
            metadata=item.metadata,
            image_bytes=item.image_bytes,
            prediction=original_prediction,
            decision=item.original_decision,
            machine_session_id=item.machine_session_id,
            confirmed_material=payload.material_confirmado,
            effective_decision=effective_decision,
            reviewed_by_user_id=user_id,
            reviewed_at=datetime.now(timezone.utc),
        )
    except EventIdConflictError as exc:
        pending_classification_store.reset_review(item)
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "EVENT_ID_CONFLICT", "message": str(exc)},
        ) from exc
    except SQLAlchemyError as exc:
        pending_classification_store.reset_review(item)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "PERSISTENCE_ERROR",
                "message": "No fue posible guardar el resultado revisado.",
            },
        ) from exc

    machine_result = ClassificationInferenceResponse(
        event_id=item.metadata.event_id,
        machine_id=item.metadata.machine_id,
        prediction=original_prediction,
        decision=effective_decision,
    )
    pending_classification_store.complete_review(
        item,
        decision=effective_decision,
        machine_result=machine_result,
    )
    return _review_result(item)


def _review_result(item: PendingClassification) -> PendingObjectReviewResult:
    if item.decision_efectiva is None or item.material_confirmado is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "PENDING_REVIEW_INCOMPLETE",
                "message": "La revisión todavía no se ha completado.",
            },
        )
    return PendingObjectReviewResult(
        pending_id=item.pending_id,
        event_id=item.metadata.event_id,
        prediction=item.prediction,
        decision_original=item.original_decision,
        material_confirmado=item.material_confirmado,
        decision_efectiva=item.decision_efectiva,
    )
